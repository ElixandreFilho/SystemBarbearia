"""Planilha Excel com os números do dashboard e a relação de atendimentos."""

from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from io import BytesIO
from uuid import UUID

import xlsxwriter
from xlsxwriter.utility import xl_rowcol_to_cell

from app.models import AppointmentStatus

STATUS_LABELS = {
    AppointmentStatus.PENDING: "Pendente",
    AppointmentStatus.CONFIRMED: "Confirmado",
    AppointmentStatus.COMPLETED: "Concluído",
    AppointmentStatus.CANCELLED: "Cancelado",
    AppointmentStatus.NO_SHOW: "Não compareceu",
}
OPEN_STATUSES = (AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED)
MONTHS = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
NAVY, BLUE, GREEN, LIGHT = "#0F1B2E", "#3F6CA6", "#2F9E78", "#EAF1FA"


@dataclass
class ReportAppointment:
    customer_id: UUID
    customer_name: str
    phone: str | None
    email: str | None
    services: list[tuple[str, int]]
    date: date
    start_time: time
    end_time: time
    minutes: int
    status: AppointmentStatus
    cents: int
    notes: str | None

    @property
    def received(self) -> int:
        return self.cents if self.status == AppointmentStatus.COMPLETED else 0

    @property
    def expected(self) -> int:
        """Marcado e ainda não atendido."""
        return self.cents if self.status in OPEN_STATUSES else 0


@dataclass
class Column:
    """Com `total`, o título precisa ser uma palavra só: a soma do Excel se refere à coluna pelo nome."""

    title: str
    width: int
    kind: str = "text"
    total: bool = False


class Report:
    def __init__(self, shop_name: str, period: str, generated_at: datetime) -> None:
        self.buffer = BytesIO()
        # Nomes e observações vêm dos clientes: nunca podem virar fórmula ou link.
        self.book = xlsxwriter.Workbook(
            self.buffer, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False}
        )
        self.book.set_properties({"title": f"Relatório | {shop_name}", "author": shop_name})
        self.shop_name = shop_name
        self.subtitle = f"{period}  |  Gerado em {generated_at:%d/%m/%Y às %H:%M}"
        base = {"font_name": "Calibri", "font_size": 11, "valign": "vcenter"}
        self.formats = {
            "text": self.book.add_format(base),
            "int": self.book.add_format({**base, "num_format": "#,##0", "align": "center"}),
            "money": self.book.add_format({**base, "num_format": '"R$" #,##0.00'}),
            "percent": self.book.add_format({**base, "num_format": "0.0%", "align": "center"}),
            "date": self.book.add_format({**base, "num_format": "dd/mm/yyyy", "align": "center"}),
            "time": self.book.add_format({**base, "num_format": "hh:mm", "align": "center"}),
        }
        self.header = self.book.add_format(
            {**base, "bold": True, "font_color": "white", "bg_color": BLUE, "align": "center", "text_wrap": True}
        )
        self.title = self.book.add_format({**base, "bold": True, "font_size": 18, "font_color": "white", "bg_color": NAVY})
        self.caption = self.book.add_format({**base, "font_color": "#C9DCF5", "bg_color": NAVY})

    def sheet(self, name: str, heading: str, columns: int, tab: str = BLUE):
        sheet = self.book.add_worksheet(name)
        sheet.hide_gridlines(2)
        sheet.set_tab_color(tab)
        sheet.set_landscape()
        sheet.set_paper(9)
        sheet.fit_to_pages(1, 0)
        sheet.set_row(0, 32)
        sheet.set_row(1, 20)
        for column in range(columns):
            sheet.write_blank(0, column, None, self.title)
            sheet.write_blank(1, column, None, self.caption)
        sheet.write_string(0, 0, f"{self.shop_name}  |  {heading}", self.title)
        sheet.write_string(1, 0, self.subtitle, self.caption)
        return sheet

    def cell(self, sheet, row: int, column: int, value, kind: str) -> None:
        style = self.formats[kind]
        if value is None:
            sheet.write_blank(row, column, None, style)
        elif kind == "text":
            sheet.write_string(row, column, str(value), style)
        elif kind == "date":
            sheet.write_datetime(row, column, datetime.combine(value, time()), style)
        elif kind == "time":
            sheet.write_number(row, column, (value.hour * 60 + value.minute) / 1440, style)
        else:
            sheet.write_number(row, column, value / 100 if kind == "money" else value, style)

    def table(self, name: str, heading: str, columns: Sequence[Column], rows: Sequence[Sequence], tab: str = BLUE):
        """Tabela do Excel com filtro, linha de totais e cabeçalho fixo."""
        sheet = self.sheet(name, heading, len(columns), tab)
        first, last = 4, 4 + max(len(rows), 1) - 1
        definitions = []
        for index, column in enumerate(columns):
            sheet.set_column(index, index, column.width)
            definition = {"header": column.title, "header_format": self.header}
            if index == 0:
                definition["total_string"] = "Total"
            elif column.total:
                total = sum(row[index] or 0 for row in rows)
                definition["total_function"] = "sum"
                definition["total_value"] = total / 100 if column.kind == "money" else total
                definition["format"] = self.formats[column.kind]
            definitions.append(definition)
        sheet.add_table(
            first - 1,
            0,
            last + 1,
            len(columns) - 1,
            {"columns": definitions, "total_row": True, "style": "Table Style Medium 2"},
        )
        for offset, row in enumerate(rows):
            for index, column in enumerate(columns):
                self.cell(sheet, first + offset, index, row[index], column.kind)
        sheet.freeze_panes(first, 1)
        sheet.repeat_rows(first - 1)
        return sheet

    def close(self) -> bytes:
        self.book.close()
        return self.buffer.getvalue()


def by_period(items: Sequence[ReportAppointment], key: Callable[[date], date]) -> list[list]:
    groups: dict[date, list[ReportAppointment]] = defaultdict(list)
    for item in items:
        groups[key(item.date)].append(item)
    return [
        [
            day,
            sum(item.status != AppointmentStatus.CANCELLED for item in group),
            sum(item.status == AppointmentStatus.COMPLETED for item in group),
            sum(item.received for item in group),
            sum(item.expected for item in group),
            sum(item.received + item.expected for item in group),
        ]
        for day, group in sorted(groups.items())
    ]


def by_customer(items: Sequence[ReportAppointment]) -> list[list]:
    groups: dict[UUID, list[ReportAppointment]] = defaultdict(list)
    for item in items:
        groups[item.customer_id].append(item)

    def count(group: list[ReportAppointment], status: AppointmentStatus) -> int:
        return sum(item.status == status for item in group)

    rows = [
        [
            group[0].customer_name,
            group[0].phone,
            group[0].email,
            len(group),
            count(group, AppointmentStatus.COMPLETED),
            count(group, AppointmentStatus.CANCELLED),
            count(group, AppointmentStatus.NO_SHOW),
            sum(item.received for item in group),
            sum(item.expected for item in group),
            max((item.date for item in group if item.status == AppointmentStatus.COMPLETED), default=None),
        ]
        for group in groups.values()
    ]
    return sorted(rows, key=lambda row: (-row[7], -row[4], row[0].casefold()))


def by_service(items: Sequence[ReportAppointment]) -> list[list]:
    groups: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    for item in items:
        if item.status == AppointmentStatus.CANCELLED:
            continue
        for name, cents in item.services:
            group = groups[name]
            group[0] += 1
            group[1] += item.status == AppointmentStatus.COMPLETED
            group[2] += cents if item.received else 0
            group[3] += cents if item.expected else 0
    return sorted(([name, *values] for name, values in groups.items()), key=lambda row: (-row[1], row[0].casefold()))


def write_summary(report: Report, items: Sequence[ReportAppointment]):
    """Primeira aba: os indicadores do dashboard. Os gráficos entram depois das demais abas."""
    sheet = report.sheet("Resumo", "Resumo do período", 11, GREEN)
    sheet.set_column(0, 0, 34)
    sheet.set_column(1, 1, 18)
    sheet.set_column(2, 10, 12)
    done = [item for item in items if item.status == AppointmentStatus.COMPLETED]
    cancelled = sum(item.status == AppointmentStatus.CANCELLED for item in items)
    missed = sum(item.status == AppointmentStatus.NO_SHOW for item in items)
    waiting = sum(item.status in OPEN_STATUSES for item in items)
    received = sum(item.received for item in items)
    expected = sum(item.expected for item in items)
    blocks = (
        (
            "Faturamento",
            (
                ("Recebido (serviços concluídos)", received, "money"),
                ("Previsto (horários marcados)", expected, "money"),
                ("Faturamento total", received + expected, "money"),
                ("Valor médio por atendimento concluído", received / len(done) if done else None, "money"),
            ),
        ),
        (
            "Atendimentos",
            (
                ("Agendamentos no período", len(items), "int"),
                ("Concluídos", len(done), "int"),
                ("Marcados", waiting, "int"),
                ("Cancelados", cancelled, "int"),
                ("Não compareceram", missed, "int"),
                ("Taxa de comparecimento", len(done) / (len(done) + missed) if done or missed else None, "percent"),
                ("Taxa de cancelamento", cancelled / len(items) if items else None, "percent"),
            ),
        ),
        (
            "Clientes",
            (
                ("Clientes atendidos", len({item.customer_id for item in done}), "int"),
                ("Clientes com agendamento", len({item.customer_id for item in items}), "int"),
            ),
        ),
    )
    label = report.book.add_format({"font_size": 11, "bottom": 1, "bottom_color": "#D5DEEA", "valign": "vcenter"})
    row = 3
    for heading, lines in blocks:
        sheet.merge_range(row, 0, row, 1, heading, report.header)
        for text, value, kind in lines:
            row += 1
            style = {"bottom": 1, "bottom_color": "#D5DEEA", "bold": True, "align": "right", "valign": "vcenter", "font_size": 11}
            style["num_format"] = {"money": '"R$" #,##0.00', "int": "#,##0", "percent": "0.0%"}[kind]
            if text == "Faturamento total":
                style |= {"bg_color": LIGHT, "font_size": 13}
            value_format = report.book.add_format(style)
            sheet.set_row(row, 20)
            sheet.write_string(row, 0, text, label)
            if value is None:
                sheet.write_string(row, 1, "Sem dados", value_format)
            else:
                sheet.write_number(row, 1, value / 100 if kind == "money" else value, value_format)
        row += 2
    return sheet


def add_revenue_chart(report: Report, sheet, source: str, rows: int, unit: str) -> None:
    chart = report.book.add_chart({"type": "column", "subtype": "stacked"})
    for column, color in ((3, GREEN), (4, BLUE)):
        chart.add_series(
            {
                "name": [source, 3, column],
                "categories": [source, 4, 0, 3 + rows, 0],
                "values": [source, 4, column, 3 + rows, column],
                "fill": {"color": color},
                "gap": 60,
            }
        )
    chart.set_title({"name": f"Faturamento por {unit}", "name_font": {"size": 13, "color": NAVY}})
    chart.set_x_axis(
        {"num_format": "mm/yyyy" if unit == "mês" else "dd/mm", "text_axis": True, "line": {"color": "#B8C4D6"}}
    )
    chart.set_y_axis(
        {"num_format": '"R$" #,##0', "major_gridlines": {"visible": True, "line": {"color": "#E3E9F2"}}}
    )
    chart.set_legend({"position": "bottom"})
    chart.set_size({"width": 640, "height": 300})
    sheet.insert_chart("D4", chart, {"description": f"Faturamento recebido e previsto por {unit}"})


def add_services_chart(report: Report, sheet, rows: int) -> None:
    chart = report.book.add_chart({"type": "bar"})
    last = 3 + min(rows, 8)
    chart.add_series(
        {
            "name": ["Serviços", 3, 1],
            "categories": ["Serviços", 4, 0, last, 0],
            "values": ["Serviços", 4, 1, last, 1],
            "fill": {"color": BLUE},
            "data_labels": {"value": True},
            "gap": 50,
        }
    )
    chart.set_title({"name": "Serviços mais procurados", "name_font": {"size": 13, "color": NAVY}})
    chart.set_y_axis({"reverse": True})
    chart.set_x_axis({"visible": False, "major_gridlines": {"visible": False}})
    chart.set_legend({"none": True})
    chart.set_size({"width": 640, "height": 280})
    sheet.insert_chart("D20", chart, {"description": "Quantidade de reservas por serviço"})


def build_report(shop_name: str, period: str, generated_at: datetime, items: Sequence[ReportAppointment]) -> bytes:
    report = Report(shop_name, period, generated_at)
    summary = write_summary(report, items)

    def revenue_columns(first: Column) -> list[Column]:
        return [
            first,
            Column("Atendimentos", 15, "int", True),
            Column("Concluídos", 14, "int", True),
            Column("Recebido", 18, "money", True),
            Column("Previsto", 18, "money", True),
            Column("Faturamento", 18, "money", True),
        ]

    months = by_period(items, lambda day: day.replace(day=1))
    days = by_period(items, lambda day: day)
    month_rows = [[f"{MONTHS[row[0].month - 1]}/{row[0].year}", *row[1:]] for row in months]
    report.table("Por mês", "Faturamento por mês", revenue_columns(Column("Mês", 16)), month_rows)
    report.table("Por dia", "Faturamento por dia", revenue_columns(Column("Dia", 16, "date")), days)

    services = by_service(items)
    report.table(
        "Serviços",
        "Serviços realizados",
        [
            Column("Serviço", 38),
            Column("Reservas", 14, "int", True),
            Column("Concluídos", 14, "int", True),
            Column("Recebido", 18, "money", True),
            Column("Previsto", 18, "money", True),
        ],
        services,
    )
    report.table(
        "Clientes",
        "Clientes do período",
        [
            Column("Cliente", 48),
            Column("Telefone", 18),
            Column("E-mail", 34),
            Column("Agendamentos", 15, "int", True),
            Column("Concluídos", 13, "int", True),
            Column("Cancelados", 13, "int", True),
            Column("Faltas", 10, "int", True),
            Column("Recebido", 17, "money", True),
            Column("Previsto", 17, "money", True),
            Column("Último atendimento", 20, "date"),
        ],
        by_customer(items),
    )
    ledger = report.table(
        "Agendamentos",
        "Relação de agendamentos",
        [
            Column("Data", 14, "date"),
            Column("Início", 10, "time"),
            Column("Fim", 10, "time"),
            Column("Cliente", 48),
            Column("Serviços", 38),
            Column("Minutos", 11, "int", True),
            Column("Situação", 17),
            Column("Valor", 16, "money"),
            Column("Recebido", 16, "money", True),
            Column("Observações", 40),
        ],
        [
            [
                item.date,
                item.start_time,
                item.end_time,
                item.customer_name,
                ", ".join(name for name, _ in item.services),
                item.minutes,
                STATUS_LABELS[item.status],
                item.cents,
                item.received,
                item.notes,
            ]
            for item in items
        ],
    )
    last_status = xl_rowcol_to_cell(3 + max(len(items), 1), 6)
    for text, color in (("Concluído", "#1C7A5A"), ("Cancelado", "#B23A3A"), ("Não compareceu", "#9A6412")):
        ledger.conditional_format(
            f"G5:{last_status}",
            {
                "type": "cell",
                "criteria": "==",
                "value": f'"{text}"',
                "format": report.book.add_format({"font_color": color, "bold": True}),
            },
        )

    if items:
        if len(months) > 1:
            add_revenue_chart(report, summary, "Por mês", len(months), "mês")
        else:
            add_revenue_chart(report, summary, "Por dia", len(days), "dia")
    if services:
        add_services_chart(report, summary, len(services))
    summary.activate()
    return report.close()
