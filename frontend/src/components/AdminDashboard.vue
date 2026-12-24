<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, ref, watch } from "vue";
import type { ApexOptions } from "apexcharts";
import { useDisplay } from "vuetify";

import { apiRequest, downloadFile } from "../services/api";
import { useAuthStore } from "../stores/auth";
import { useThemeStore } from "../stores/theme";
import {
  addDays,
  errorText,
  formatDate,
  formatMoney,
  formatTime,
  parseDate,
  statusLabel,
} from "../utils/format";
import {
  MONTHS,
  daysIn,
  newPeriod,
  periodLabel,
  rangeOf,
  rangeQuery,
  shiftPeriod,
  shortDate,
  type DateRange,
  type Period,
} from "../utils/period";
import AppointmentHistory, {
  type HistoryCustomer,
  type HistoryView,
} from "./AppointmentHistory.vue";
import ColumnChart from "./ColumnChart.vue";
import PeriodPicker from "./PeriodPicker.vue";

// A biblioteca de gráficos é pesada e só esta tela precisa dela.
const ApexChart = defineAsyncComponent(() => import("vue3-apexcharts"));

const emit = defineEmits<{
  error: [message: string];
  openAgenda: [];
  openCustomer: [item: HistoryCustomer];
}>();

interface DashboardStats {
  total_appointments: number;
  confirmed_appointments: number;
  completed_appointments: number;
  cancelled_appointments: number;
  no_show_appointments: number;
  total_revenue_cents: number;
  customers: number;
  popular_services: { name: string; bookings: number; revenue_cents: number }[];
  daily_bookings: {
    date: string;
    bookings: number;
    completed: number;
    revenue_cents: number;
    received_cents: number;
  }[];
}

interface UpcomingAppointment {
  id: string;
  customer_name: string;
  service_names: string[];
  date: string;
  start_time: string;
  end_time: string;
  status: string;
  total_price_cents: number;
}

const auth = useAuthStore();
const { width } = useDisplay();
const today = formatDate(new Date());
const period = ref<Period>(newPeriod("month"));
const loadedPeriod = ref<Period>(period.value);
const trendRange = ref<DateRange | null>(null);
const exporting = ref(false);
const metric = ref<"revenue" | "bookings">("revenue");
const loading = ref(true);
const stats = ref<DashboardStats | null>(null);
const previous = ref<DashboardStats | null>(null);
const trendDays = ref<DashboardStats["daily_bookings"]>([]);
const upcoming = ref<UpcomingAppointment[]>([]);
const loads = ref(0);
const narrow = computed(() => width.value < 600);
const historyOpen = ref(false);
const historyView = ref<HistoryView>("appointments");
let requestId = 0;

function fetchStats(range: DateRange | null) {
  return apiRequest<DashboardStats>(
    `/admin/appointments/dashboard?${rangeQuery(range)}`,
    {},
    auth.accessToken ?? undefined,
  );
}

async function loadStats() {
  const id = ++requestId;
  const selected = period.value;
  const range = rangeOf(selected);
  // Um dia só não forma uma evolução: o gráfico mostra a semana que termina nele.
  const chartRange =
    range && range.from === range.to
      ? { from: addDays(range.to, -6), to: range.to }
      : range;
  loading.value = true;
  try {
    const [current, before, wider] = await Promise.all([
      fetchStats(range),
      range ? fetchStats(rangeOf(shiftPeriod(selected, -1))) : null,
      chartRange === range ? null : fetchStats(chartRange),
    ]);
    if (id !== requestId) return;
    stats.value = current;
    previous.value = before;
    trendDays.value = (wider ?? current).daily_bookings;
    trendRange.value = chartRange;
    loadedPeriod.value = selected;
    loads.value += 1;
  } catch (error) {
    if (id === requestId)
      emit(
        "error",
        errorText(error, "Não foi possível carregar os indicadores."),
      );
  } finally {
    if (id === requestId) loading.value = false;
  }
}
watch(period, loadStats);

async function exportSpreadsheet() {
  const range = rangeOf(period.value);
  exporting.value = true;
  try {
    await downloadFile(
      `/admin/reports/spreadsheet?${rangeQuery(range)}`,
      `relatorio-${range ? `${range.from}-a-${range.to}` : "completo"}.xlsx`,
      auth.accessToken ?? undefined,
    );
  } catch (error) {
    emit("error", errorText(error, "Não foi possível gerar a planilha."));
  } finally {
    exporting.value = false;
  }
}

function openHistory(view: HistoryView) {
  historyView.value = view;
  historyOpen.value = true;
}

async function loadUpcoming() {
  try {
    const now = new Date().toTimeString().slice(0, 5);
    const items = await apiRequest<UpcomingAppointment[]>(
      `/admin/appointments?from=${today}&status=CONFIRMED&limit=50`,
      {},
      auth.accessToken ?? undefined,
    );
    upcoming.value = items
      .filter((item) => item.date > today || formatTime(item.end_time) > now)
      .slice(0, 5);
  } catch (error) {
    emit(
      "error",
      errorText(error, "Não foi possível carregar os próximos atendimentos."),
    );
  }
}

onMounted(() => Promise.all([loadStats(), loadUpcoming()]));

const percent = (part: number, whole: number) =>
  whole ? (part / whole) * 100 : null;
const showPercent = (value: number | null) =>
  value === null ? "—" : `${Math.round(value)}%`;

function summary(data: DashboardStats) {
  const attended = data.total_appointments - data.no_show_appointments;
  return {
    revenue: data.total_revenue_cents,
    bookings: data.total_appointments,
    ticket: attended ? data.total_revenue_cents / attended : null,
    attendance: percent(
      data.completed_appointments,
      data.completed_appointments + data.no_show_appointments,
    ),
    cancellation: percent(
      data.cancelled_appointments,
      data.total_appointments + data.cancelled_appointments,
    ),
  };
}

type Delta = { text: string; icon: string; tone: string } | null;

function delta(
  current: number | null,
  before: number | null | undefined,
  { points = false, lowerIsBetter = false } = {},
): Delta {
  if (current === null || before === null || before === undefined) return null;
  if (!points && !before) return null;
  const change = Math.round(
    points ? current - before : ((current - before) / before) * 100,
  );
  if (!change) return { text: "estável", icon: "mdi-minus", tone: "flat" };
  const good = change > 0 !== lowerIsBetter;
  return {
    text: `${Math.abs(change)}${points ? " p.p." : "%"}`,
    icon: change > 0 ? "mdi-arrow-up" : "mdi-arrow-down",
    tone: good ? "good" : "bad",
  };
}

const kpis = computed(() => {
  if (!stats.value) return [];
  const now = summary(stats.value);
  const before = previous.value ? summary(previous.value) : null;
  return [
    {
      label: "Faturamento",
      icon: "mdi-cash-multiple",
      value: formatMoney(now.revenue),
      delta: delta(now.revenue, before?.revenue),
      note: "Sem cancelados e faltas",
    },
    {
      label: "Atendimentos",
      icon: "mdi-calendar-check-outline",
      value: String(now.bookings),
      delta: delta(now.bookings, before?.bookings),
      note: `${stats.value.completed_appointments} concluídos`,
    },
    {
      label: "Ticket médio",
      icon: "mdi-receipt-text-outline",
      value: now.ticket === null ? "—" : formatMoney(now.ticket),
      delta: delta(now.ticket, before?.ticket),
      note: "Valor por atendimento",
    },
    {
      label: "Comparecimento",
      icon: "mdi-account-check-outline",
      value: showPercent(now.attendance),
      delta: delta(now.attendance, before?.attendance, { points: true }),
      note: `${stats.value.no_show_appointments} não compareceram`,
    },
    {
      label: "Cancelamento",
      icon: "mdi-calendar-remove-outline",
      value: showPercent(now.cancellation),
      delta: delta(now.cancellation, before?.cancellation, {
        points: true,
        lowerIsBetter: true,
      }),
      note: `${stats.value.cancelled_appointments} cancelados`,
    },
  ];
});
const comparison = computed(() => {
  if (loadedPeriod.value.kind === "all")
    return "Todo o histórico, incluindo horários futuros";
  const before = periodLabel(shiftPeriod(loadedPeriod.value, -1)).toLowerCase();
  if (
    previous.value &&
    !previous.value.total_appointments &&
    !previous.value.cancelled_appointments
  )
    return `Sem movimento em ${before} para comparar`;
  return `Variação em relação a ${before}`;
});

/** Dias sem atendimento entram como zero; períodos longos viram meses. */
const trend = computed(() => {
  const byDate = new Map(trendDays.value.map((item) => [item.date, item]));
  const range = trendRange.value ?? {
    from: trendDays.value[0]?.date ?? today,
    to: trendDays.value.at(-1)?.date ?? today,
  };
  const monthly = daysIn(range) > 62;
  const oneYear = range.from.slice(0, 4) === range.to.slice(0, 4);
  const points = new Map<
    string,
    {
      label: string;
      name: string;
      bookings: number;
      completed: number;
      revenue: number;
      received: number;
    }
  >();
  for (let date = range.from; date <= range.to; date = addDays(date, 1)) {
    const key = monthly ? date.slice(0, 7) : date;
    const month = MONTHS[Number(date.slice(5, 7)) - 1];
    const point = points.get(key) ?? {
      label: monthly
        ? month.slice(0, 3).toLowerCase() +
          (oneYear ? "" : `/${date.slice(2, 4)}`)
        : shortDate(date),
      name: monthly ? `${month} de ${date.slice(0, 4)}` : shortDate(date),
      bookings: 0,
      completed: 0,
      revenue: 0,
      received: 0,
    };
    const day = byDate.get(date);
    point.bookings += day?.bookings ?? 0;
    point.completed += day?.completed ?? 0;
    point.revenue += day?.revenue_cents ?? 0;
    point.received += day?.received_cents ?? 0;
    points.set(key, point);
  }
  return { monthly, points: [...points.values()] };
});
const trendTitle = computed(() => {
  const what = metric.value === "revenue" ? "Faturamento" : "Atendimentos";
  return `${what} por ${trend.value.monthly ? "mês" : "dia"}`;
});
const trendNote = computed(() =>
  loadedPeriod.value.kind === "day" && trendRange.value
    ? `7 dias até ${shortDate(trendRange.value.to)}`
    : periodLabel(loadedPeriod.value),
);
/** Parte de baixo e de cima de cada coluna, na mesma ordem das cores. */
const trendParts = computed(() =>
  trend.value.points.map((point) =>
    metric.value === "revenue"
      ? [point.received, point.revenue - point.received]
      : [point.completed, point.bookings - point.completed],
  ),
);
const trendNames = computed(() =>
  metric.value === "revenue"
    ? ["Recebido", "Previsto"]
    : ["Concluídos", "Marcados e faltas"],
);
const showMetric = (value: number) =>
  metric.value === "revenue" ? formatMoney(value) : String(value);
const trendSummary = computed(() => {
  const [done, open] = [0, 1].map((part) =>
    trendParts.value.reduce((sum, parts) => sum + parts[part], 0),
  );
  const totals = trendParts.value.map(([first, second]) => first + second);
  const top = Math.max(0, ...totals);
  return {
    total: done + open,
    parts: [done, open],
    best: top
      ? `${trend.value.points[totals.indexOf(top)].name}: ${showMetric(top)}`
      : "",
  };
});
const trendSeries = computed(() =>
  trendNames.value.map((name, part) => ({
    name,
    data: trendParts.value.map((parts) =>
      metric.value === "revenue" ? parts[part] / 100 : parts[part],
    ),
  })),
);
// O ApexCharts não resolve variáveis CSS: aqui as cores precisam ser hexadecimais.
// "done" e "booked" valem para o gráfico e para o painel Situação.
const DARK_CHART = {
  done: "#2f9e78",
  booked: "#5b8fd9",
  missed: "#c98a2b",
  cancelled: "#d8665b",
  pending: "#8b96a8",
  text: "#aab4c4",
  surface: "#0b1734",
  grid: "#1c2d4d",
};
const LIGHT_CHART = {
  done: "#2f9e78",
  booked: "#2b2e33",
  missed: "#b5761a",
  cancelled: "#cf4a3f",
  pending: "#8d929b",
  text: "#565c66",
  surface: "#ffffff",
  grid: "#e2e4e8",
};
const theme = useThemeStore();
const chart = computed(() => (theme.isLight ? LIGHT_CHART : DARK_CHART));
const compactMoney = new Intl.NumberFormat("pt-BR", {
  notation: "compact",
  maximumFractionDigits: 1,
});
const trendOptions = computed<ApexOptions>(() => {
  const money = metric.value === "revenue";
  return {
    chart: {
      type: "bar",
      stacked: true,
      toolbar: { show: false },
      zoom: { enabled: false },
      fontFamily: "Manrope, sans-serif",
      animations: {
        enabled: !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
      },
    },
    colors: [chart.value.done, chart.value.booked],
    plotOptions: {
      bar: {
        columnWidth: trend.value.points.length > 12 ? "72%" : "46%",
        borderRadius: narrow.value && trend.value.points.length > 12 ? 1 : 4,
        borderRadiusApplication: "end",
        borderRadiusWhenStacked: "last",
      },
    },
    legend: { show: false },
    dataLabels: { enabled: false },
    // Traço da cor do painel: separa as duas partes da coluna.
    stroke: { width: 1, colors: [chart.value.surface] },
    grid: { borderColor: chart.value.grid, padding: { left: 8, right: 8 } },
    xaxis: {
      categories: trend.value.points.map((point) => point.label),
      labels: {
        rotate: 0,
        hideOverlappingLabels: true,
        // Com muitos dias, só alguns rótulos: todos juntos ficam ilegíveis.
        formatter: (value) => {
          const labels = trend.value.points.map((point) => point.label);
          const step = Math.ceil(labels.length / (narrow.value ? 6 : 12));
          return labels.indexOf(String(value)) % step ? "" : String(value);
        },
        style: { colors: chart.value.text },
      },
      axisBorder: { show: false },
      axisTicks: { show: false },
    },
    yaxis: {
      min: 0,
      forceNiceScale: true,
      labels: {
        style: { colors: chart.value.text },
        formatter: (value) =>
          money
            ? `R$ ${compactMoney.format(value)}`
            : String(Math.round(value)),
      },
    },
    tooltip: {
      theme: theme.isLight ? "light" : "dark",
      shared: true,
      intersect: false,
      x: {
        formatter: (_, options) =>
          trend.value.points[options?.dataPointIndex ?? 0]?.name ?? "",
      },
      y: {
        formatter: (value) =>
          money ? formatMoney(value * 100) : String(value),
      },
    },
  };
});

const statuses = computed(() => {
  const data = stats.value;
  if (!data) return [];
  const pending =
    data.total_appointments -
    data.confirmed_appointments -
    data.completed_appointments -
    data.no_show_appointments;
  // A ordem separa âmbar e vermelho, que se confundem para daltônicos.
  const items = [
    {
      label: "Concluídos",
      value: data.completed_appointments,
      color: chart.value.done,
    },
    {
      label: "Não compareceram",
      value: data.no_show_appointments,
      color: chart.value.missed,
    },
    {
      label: "Confirmados",
      value: data.confirmed_appointments,
      color: chart.value.booked,
    },
    {
      label: "Cancelados",
      value: data.cancelled_appointments,
      color: chart.value.cancelled,
    },
    ...(pending > 0
      ? [{ label: "Pendentes", value: pending, color: chart.value.pending }]
      : []),
  ];
  const total = items.reduce((sum, item) => sum + item.value, 0);
  return items.map((item) => ({
    ...item,
    share: showPercent(percent(item.value, total)),
  }));
});
const topServices = computed(() => {
  const items = stats.value?.popular_services ?? [];
  const max = Math.max(1, ...items.map((item) => item.bookings));
  return items.map((item) => ({
    ...item,
    width: `${(item.bookings / max) * 100}%`,
  }));
});
const historyLinks = computed(() => [
  {
    view: "appointments" as const,
    icon: "mdi-calendar-text-outline",
    label: "Agendamentos",
    note: "Serviço, valor e situação",
    count:
      (stats.value?.total_appointments ?? 0) +
      (stats.value?.cancelled_appointments ?? 0),
  },
  {
    view: "customers" as const,
    icon: "mdi-account-group-outline",
    label: "Clientes",
    note: "Lista de nomes, sem repetir",
    count: stats.value?.customers ?? 0,
  },
]);
const weekdays = computed(() => {
  const names = [
    "segunda",
    "terça",
    "quarta",
    "quinta",
    "sexta",
    "sábado",
    "domingo",
  ];
  const counts = names.map(() => 0);
  for (const item of stats.value?.daily_bookings ?? [])
    counts[(parseDate(item.date).getDay() + 6) % 7] += item.bookings;
  return names.map((name, index) => ({
    label: name.slice(0, 3),
    name,
    value: counts[index],
  }));
});
const peakOf = (items: { name: string; value: number }[]) => {
  const top = Math.max(0, ...items.map((item) => item.value));
  return items.filter((item) => item.value === top && top > 0);
};
const weekdayNote = computed(() => {
  const peak = peakOf(weekdays.value);
  return peak.length === 1
    ? `Mais movimento: ${peak[0].name}`
    : "Total no período";
});
const dayLabel = (date: string) =>
  date === today
    ? "hoje"
    : date === addDays(today, 1)
      ? "amanhã"
      : `${date.slice(8)}/${date.slice(5, 7)}`;
</script>

<template>
  <div class="dashboard" :aria-busy="loading">
    <div class="dashboard-bar">
      <p>{{ comparison }}</p>
      <v-btn
        class="secondary-button dashboard-export"
        prepend-icon="mdi-microsoft-excel"
        :loading="exporting"
        @click="exportSpreadsheet"
        >Exportar Planilha</v-btn
      >
      <PeriodPicker v-model="period" class="dashboard-period" />
    </div>
    <v-progress-linear
      class="dashboard-loading"
      :active="loading"
      indeterminate
      color="steel-blue"
      aria-label="Carregando indicadores"
    />

    <template v-if="stats">
      <section class="kpis" aria-label="Indicadores">
        <article v-for="kpi in kpis" :key="kpi.label" class="panel kpi">
          <span class="kpi-label"
            ><v-icon :icon="kpi.icon" size="18" aria-hidden="true" />{{
              kpi.label
            }}</span
          >
          <strong>{{ kpi.value }}</strong>
          <span class="kpi-foot">
            <span
              v-if="kpi.delta"
              class="kpi-delta"
              :class="`kpi-delta--${kpi.delta.tone}`"
              ><v-icon
                :icon="kpi.delta.icon"
                size="14"
                aria-hidden="true"
              /><span v-if="kpi.delta.tone !== 'flat'" class="sr-only"
                >{{
                  kpi.delta.icon === "mdi-arrow-up" ? "aumento de" : "queda de"
                }}
              </span>
              {{ kpi.delta.text }}</span
            >
            <small>{{ kpi.note }}</small>
          </span>
        </article>
      </section>

      <div class="dashboard-grid">
        <section class="panel dashboard-trend">
          <header class="panel-heading">
            <span class="panel-icon"><v-icon icon="mdi-chart-line" /></span>
            <div>
              <h2>{{ trendTitle }}</h2>
              <p>{{ trendNote }}</p>
            </div>
            <div class="segmented" role="group" aria-label="Medida do gráfico">
              <button
                type="button"
                :aria-pressed="metric === 'revenue'"
                @click="metric = 'revenue'"
              >
                Faturamento
              </button>
              <button
                type="button"
                :aria-pressed="metric === 'bookings'"
                @click="metric = 'bookings'"
              >
                Atendimentos
              </button>
            </div>
          </header>
          <div class="trend-summary">
            <div>
              <small>Total</small>
              <strong>{{ showMetric(trendSummary.total) }}</strong>
            </div>
            <div v-for="(name, part) in trendNames" :key="name">
              <small
                ><i
                  :style="{ background: [chart.done, chart.booked][part] }"
                />{{ name }}</small
              >
              <strong>{{ showMetric(trendSummary.parts[part]) }}</strong>
            </div>
            <div v-if="trendSummary.best">
              <small>{{ trend.monthly ? "Melhor mês" : "Melhor dia" }}</small>
              <strong>{{ trendSummary.best }}</strong>
            </div>
          </div>
          <p v-if="!trendSummary.total" class="panel-empty">
            Nenhum movimento neste período.
          </p>
          <!-- Ao atualizar opções, o ApexCharts perde o formato do eixo; a key recria o gráfico. -->
          <ApexChart
            :key="`${loads}-${metric}-${narrow}-${theme.isLight}`"
            v-if="trendSummary.total"
            type="bar"
            height="280"
            :options="trendOptions"
            :series="trendSeries"
          />
          <details class="data-table">
            <summary>Ver em tabela</summary>
            <div tabindex="0" role="region" :aria-label="trendTitle">
              <table>
                <thead>
                  <tr>
                    <th scope="col">{{ trend.monthly ? "Mês" : "Dia" }}</th>
                    <th scope="col">Atendimentos</th>
                    <th scope="col">Recebido</th>
                    <th scope="col">Previsto</th>
                    <th scope="col">Faturamento</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="point in trend.points" :key="point.label">
                    <th scope="row">{{ point.label }}</th>
                    <td>{{ point.bookings }}</td>
                    <td>{{ formatMoney(point.received) }}</td>
                    <td>{{ formatMoney(point.revenue - point.received) }}</td>
                    <td>{{ formatMoney(point.revenue) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </details>
        </section>

        <section class="panel dashboard-status">
          <header class="panel-heading">
            <span class="panel-icon"
              ><v-icon icon="mdi-checkbox-marked-circle-outline"
            /></span>
            <div>
              <h2>Situação</h2>
              <p>Como terminaram as reservas</p>
            </div>
          </header>
          <div class="status-bar" aria-hidden="true">
            <template v-for="item in statuses" :key="item.label">
              <i
                v-if="item.value"
                :style="{ flexGrow: item.value, background: item.color }"
              />
            </template>
          </div>
          <ul class="status-list">
            <li v-for="item in statuses" :key="item.label">
              <i :style="{ background: item.color }" aria-hidden="true" />
              <span>{{ item.label }}</span>
              <strong>{{ item.value }}</strong>
              <small>{{ item.share }}</small>
            </li>
          </ul>
        </section>

        <section class="panel dashboard-third">
          <header class="panel-heading">
            <span class="panel-icon"><v-icon icon="mdi-content-cut" /></span>
            <div>
              <h2>Serviços mais procurados</h2>
              <p>Reservas e faturamento</p>
            </div>
          </header>
          <p v-if="!topServices.length" class="panel-empty">
            Nenhum atendimento no período.
          </p>
          <ol v-else class="ranking">
            <li v-for="service in topServices" :key="service.name">
              <span>{{ service.name }}</span>
              <strong>{{ service.bookings }}</strong>
              <span class="ranking-track" aria-hidden="true"
                ><i :style="{ width: service.width }"
              /></span>
              <small>{{ formatMoney(service.revenue_cents) }}</small>
            </li>
          </ol>
        </section>

        <section class="panel dashboard-third">
          <header class="panel-heading">
            <span class="panel-icon"
              ><v-icon icon="mdi-clipboard-text-clock-outline"
            /></span>
            <div>
              <h2>Histórico de atendimentos</h2>
              <p>{{ periodLabel(loadedPeriod) }}</p>
            </div>
          </header>
          <div class="history-shortcuts">
            <button
              v-for="item in historyLinks"
              :key="item.view"
              type="button"
              aria-haspopup="dialog"
              @click="openHistory(item.view)"
            >
              <v-icon :icon="item.icon" size="22" aria-hidden="true" />
              <span
                ><strong>{{ item.label }}</strong
                ><small>{{ item.note }}</small></span
              >
              <b>{{ item.count }}</b>
              <v-icon icon="mdi-chevron-right" size="20" aria-hidden="true" />
            </button>
          </div>
          <AppointmentHistory
            v-model="historyOpen"
            :initial-period="loadedPeriod"
            :initial-view="historyView"
            @open-customer="emit('openCustomer', $event)"
          />
        </section>

        <section class="panel dashboard-third">
          <header class="panel-heading">
            <span class="panel-icon"
              ><v-icon icon="mdi-calendar-week-outline"
            /></span>
            <div>
              <h2>Dias da semana</h2>
              <p>{{ weekdayNote }}</p>
            </div>
          </header>
          <p v-if="!stats.total_appointments" class="panel-empty">
            Nenhum atendimento no período.
          </p>
          <ColumnChart v-else :items="weekdays" />
        </section>
      </div>
    </template>

    <section class="panel">
      <header class="panel-heading">
        <span class="panel-icon"
          ><v-icon icon="mdi-calendar-clock-outline"
        /></span>
        <div>
          <h2>Próximos atendimentos</h2>
          <p>Confirmados daqui para a frente</p>
        </div>
        <v-btn
          class="panel-action"
          variant="outlined"
          @click="emit('openAgenda')"
          >Ver agenda</v-btn
        >
      </header>
      <p v-if="!upcoming.length" class="panel-empty">
        Nenhum atendimento marcado daqui para a frente.
      </p>
      <div v-else class="panel-list">
        <article v-for="item in upcoming" :key="item.id" class="list-card">
          <span class="list-card-time"
            >{{ formatTime(item.start_time)
            }}<small>{{ dayLabel(item.date) }}</small></span
          >
          <div class="list-card-main">
            <strong>{{ item.customer_name }}</strong>
            <span>{{ item.service_names.join(" · ") }}</span>
          </div>
          <div class="list-card-meta">
            <strong>{{ formatMoney(item.total_price_cents) }}</strong>
            <span class="status-dot status-dot--on">{{
              statusLabel(item.status)
            }}</span>
          </div>
        </article>
      </div>
    </section>
  </div>
</template>

<style scoped>
/* Os cortes seguem a largura do painel, que muda com o menu lateral. */
.dashboard {
  display: grid;
  min-width: 0;
  gap: 14px;
  container-type: inline-size;
}
.dashboard-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.dashboard-bar p {
  margin: 0;
  color: var(--text-muted);
  font-size: 0.85rem;
}
.dashboard-bar .dashboard-period {
  width: 100%;
}
.dashboard-export .v-icon {
  color: var(--text-success);
}
.trend-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 12px 28px;
  margin-bottom: 8px;
}
.trend-summary small {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--text-muted);
  font-size: 0.76rem;
}
.trend-summary i {
  width: 10px;
  height: 10px;
  border-radius: 3px;
}
.trend-summary strong {
  color: var(--color-paper);
  font-size: 0.98rem;
}
.trend-summary div:first-child strong {
  font-size: 1.35rem;
  line-height: 1.2;
}
.history-shortcuts {
  display: grid;
  gap: 10px;
}
.history-shortcuts button {
  display: flex;
  min-height: 68px;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border: 1px solid rgba(var(--color-steel-blue-rgb), 0.45);
  border-radius: 10px;
  background: rgba(var(--color-steel-blue-rgb), 0.12);
  color: var(--color-paper);
  cursor: pointer;
  text-align: left;
}
.history-shortcuts button:hover {
  background: rgba(var(--color-steel-blue-rgb), 0.26);
}
.history-shortcuts button:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}
.history-shortcuts .v-icon {
  flex: none;
  color: var(--text-accent);
}
.history-shortcuts span {
  display: grid;
  min-width: 0;
  flex: 1;
}
.history-shortcuts strong {
  font-size: 0.9rem;
}
.history-shortcuts small {
  color: var(--text-muted);
  font-size: 0.76rem;
}
.history-shortcuts b {
  font-size: 1.15rem;
  font-variant-numeric: tabular-nums;
}
.dashboard-loading {
  margin: -8px 0;
}
.kpis,
.dashboard-grid {
  display: grid;
  gap: 14px;
}
.kpis {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.kpi {
  display: flex;
  flex-direction: column;
  padding: 16px;
  container-type: inline-size;
}
.kpi:first-child {
  grid-column: 1 / -1;
}
.kpi-label {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--text-muted);
  font-size: 0.8rem;
}
.kpi-label .v-icon {
  color: var(--bar-strong);
}
@container (max-width: 125px) {
  .kpi-label .v-icon {
    display: none;
  }
}
/* O valor acompanha o cartão, para "R$ 12.345,00" caber em uma linha. */
.kpi > strong {
  margin: 10px 0 8px;
  color: var(--color-paper);
  font-size: clamp(1rem, 16cqi, 1.65rem);
  font-weight: 600;
  line-height: 1.2;
}
.kpi-foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 8px;
  margin-top: auto;
}
.kpi-foot small {
  color: var(--text-muted);
  font-size: 0.74rem;
}
.kpi-delta {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 2px 7px;
  border-radius: 99px;
  background: rgba(var(--color-slate-rgb), 0.18);
  color: var(--color-paper);
  font-size: 0.74rem;
  font-weight: 600;
  white-space: nowrap;
}
.kpi-delta--good {
  background: rgba(var(--success-rgb), 0.24);
  color: var(--text-success);
}
.kpi-delta--bad {
  background: rgba(var(--danger-line-rgb), 0.22);
  color: var(--text-danger);
}
.dashboard-grid {
  grid-template-columns: minmax(0, 1fr);
}
.dashboard-trend .segmented {
  margin-left: auto;
}
.status-bar {
  display: flex;
  overflow: hidden;
  height: 10px;
  gap: 2px;
  border-radius: 99px;
}
.status-bar i {
  min-width: 3px;
  flex: 1 1 0;
}
.status-list,
.ranking {
  margin: 0;
  padding: 0;
  list-style: none;
}
.status-list {
  margin-top: 10px;
}
.status-list li {
  display: grid;
  grid-template-columns: 10px minmax(0, 1fr) auto 44px;
  align-items: center;
  gap: 10px;
  padding: 12px 0;
  border-top: 1px solid rgba(var(--color-slate-rgb), 0.16);
  color: var(--color-paper);
  font-size: 0.86rem;
}
.status-list li:first-child {
  border-top: 0;
}
.status-list i {
  width: 10px;
  height: 10px;
  border-radius: 50%;
}
.status-list small,
.status-list strong {
  font-variant-numeric: tabular-nums;
  text-align: right;
}
.status-list small {
  color: var(--text-muted);
}
.ranking {
  display: grid;
  gap: 16px;
}
.ranking li {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 6px 12px;
  color: var(--color-paper);
  font-size: 0.86rem;
}
.ranking strong {
  text-align: right;
}
.ranking li > span:first-child {
  overflow-wrap: anywhere;
}
.ranking-track {
  height: 8px;
  border-radius: 4px;
  background: rgba(var(--color-steel-blue-rgb), 0.16);
}
.ranking-track i {
  display: block;
  height: 100%;
  border-radius: 4px;
  background: var(--bar-strong);
}
.ranking small {
  min-width: 76px;
  color: var(--text-muted);
  font-size: 0.76rem;
  text-align: right;
}
.data-table summary {
  display: inline-flex;
  min-height: 44px;
  align-items: center;
  color: var(--text-accent);
  cursor: pointer;
  font-size: 0.82rem;
}
.data-table > div {
  overflow: auto;
  max-height: 260px;
}
.data-table table {
  width: 100%;
  border-collapse: collapse;
  color: var(--color-paper);
  font-size: 0.82rem;
  font-variant-numeric: tabular-nums;
}
.data-table th,
.data-table td {
  padding: 8px;
  border-bottom: 1px solid rgba(var(--color-slate-rgb), 0.16);
  text-align: right;
}
.data-table th:first-child {
  text-align: left;
}
.data-table thead th {
  position: sticky;
  top: 0;
  background: var(--card-solid);
  color: var(--text-muted);
}

@container (min-width: 560px) {
  .kpis {
    grid-template-columns: repeat(6, minmax(0, 1fr));
  }
  .kpi {
    grid-column: span 2;
  }
  .kpi:first-child,
  .kpi:nth-child(2) {
    grid-column: span 3;
  }
  .dashboard-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .dashboard-trend {
    grid-column: 1 / -1;
  }
}
@container (min-width: 860px) {
  .kpis {
    grid-template-columns: repeat(5, minmax(0, 1fr));
  }
  .kpi:nth-child(n) {
    grid-column: auto;
  }
  .dashboard-grid {
    grid-template-columns: repeat(6, minmax(0, 1fr));
  }
  .dashboard-trend {
    grid-column: span 4;
  }
  .dashboard-status,
  .dashboard-third {
    grid-column: span 2;
  }
}
@container (max-width: 559px) {
  .dashboard-bar .segmented,
  .dashboard-trend .segmented {
    width: 100%;
  }
}
</style>
