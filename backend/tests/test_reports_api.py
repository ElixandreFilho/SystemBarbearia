from datetime import timedelta
from io import BytesIO
from zipfile import ZipFile

import pytest

REPORTS = "/api/v1/admin/reports"


@pytest.fixture
def admin(api):
    return api.headers("admin@example.com")


def add(api, name: str, service: str, day, start: str, status: str, cents: int, notes: str | None = None) -> None:
    api.sql(
        "WITH a AS (INSERT INTO appointments (id, shop_id, customer_id, date, start_time, end_time, status, total_price_cents,"
        " total_duration_minutes, notes, created_by) VALUES (gen_random_uuid(), (SELECT shop_id FROM users WHERE id = :customer), :customer, :day, CAST(:start AS time),"
        " CAST(:start AS time) + interval '30 min', CAST(:status AS appointment_status), :cents, 30, :notes, :customer)"
        " RETURNING id) INSERT INTO appointment_services (id, appointment_id, service_id, price_cents_snapshot,"
        " duration_minutes_snapshot) SELECT gen_random_uuid(), id, :service, :cents, 30 FROM a",
        customer=api.customer(name),
        service=api.service(service),
        day=day,
        start=start,
        status=status,
        cents=cents,
        notes=notes,
    )


@pytest.fixture
def history(api, today):
    last_month = today.replace(day=1) - timedelta(days=1)
    add(api, "Ana", "Corte", today, "09:00", "COMPLETED", 4000)
    add(api, "Ana", "Barba", today, "10:00", "COMPLETED", 3000)
    add(api, "Ana", "Corte", last_month, "09:00", "COMPLETED", 4000)
    add(api, "Bruno", "Corte", today, "11:00", "CONFIRMED", 4000, "=HYPERLINK(\"http://x\")")
    add(api, "Carla", "Corte", today, "15:00", "CANCELLED", 4000)
    return last_month


def test_customers_appear_once_with_their_full_history(api, admin, today, history):
    params = {"from": str(today), "to": str(today)}
    listed = api.client.get(f"{REPORTS}/customers", params=params, headers=admin).json()
    assert [(item["customer_name"], item["customer_completed_count"]) for item in listed] == [("Ana", 3), ("Bruno", 0)]
    page = api.client.get(f"{REPORTS}/customers", params={"limit": 1, "offset": 1}, headers=admin).json()
    assert [item["customer_name"] for item in page] == ["Bruno"]
    dashboard = api.client.get("/api/v1/admin/appointments/dashboard", params=params, headers=admin).json()
    assert (dashboard["customers"], dashboard["received_cents"], dashboard["total_revenue_cents"]) == (2, 7000, 11000)


def test_reports_are_only_for_the_admin(api, today):
    ana = api.headers("ana@example.com")
    for path in ("customers", "spreadsheet"):
        assert api.client.get(f"{REPORTS}/{path}").status_code == 401
        assert api.client.get(f"{REPORTS}/{path}", headers=ana).status_code == 403


def test_spreadsheet_matches_the_dashboard(api, admin, history):
    openpyxl = pytest.importorskip("openpyxl")
    response = api.client.get(f"{REPORTS}/spreadsheet", headers=admin)
    assert response.status_code == 200, response.text
    book = openpyxl.load_workbook(BytesIO(response.content), data_only=True)
    assert book.sheetnames == ["Resumo", "Por mês", "Por dia", "Serviços", "Clientes", "Agendamentos"]
    summary = {row[0]: row[1] for row in book["Resumo"].iter_rows(min_row=4, max_col=2, values_only=True) if row[0]}
    assert summary["Recebido (serviços concluídos)"] == 110
    assert summary["Previsto (horários marcados)"] == 40
    assert summary["Faturamento total"] == 150
    assert (summary["Concluídos"], summary["Cancelados"], summary["Clientes atendidos"]) == (3, 1, 1)
    customers = list(book["Clientes"].iter_rows(min_row=5, values_only=True))
    assert [(row[0], row[4], row[7]) for row in customers] == [("Ana", 3, 110), ("Bruno", 0, 0), ("Carla", 0, 0), ("Total", 3, 110)]
    # Nome de coluna com espaço quebra a soma da linha de totais.
    tables = [table for sheet in book for table in sheet.tables.values()]
    summed = [column.name for table in tables for column in table.tableColumns if column.totalsRowFunction]
    assert "Previsto" in summed and not any(" " in name for name in summed)
    # O texto do cliente continua texto, não vira fórmula.
    sheets = ZipFile(BytesIO(response.content))
    assert not any(b"HYPERLINK" in sheets.read(name) for name in sheets.namelist() if "worksheets/" in name)
    assert api.sql("SELECT count(*) FROM audit_logs WHERE action = 'REPORT_EXPORTED'")[0][0] == 1


def test_spreadsheet_works_without_appointments_and_rejects_inverted_dates(api, admin, today):
    empty = api.client.get(f"{REPORTS}/spreadsheet", params={"from": str(today)}, headers=admin)
    assert empty.status_code == 200 and empty.content.startswith(b"PK")
    inverted = {"from": str(today), "to": str(today - timedelta(days=1))}
    assert api.client.get(f"{REPORTS}/spreadsheet", params=inverted, headers=admin).status_code == 422
