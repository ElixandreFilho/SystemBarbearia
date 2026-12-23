<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, ref } from "vue";
import type { ApexOptions } from "apexcharts";
import { useDisplay } from "vuetify";

import { apiRequest } from "../services/api";
import { useAuthStore } from "../stores/auth";
import {
  addDays,
  errorText,
  formatDate,
  formatMoney,
  formatTime,
  parseDate,
  statusLabel,
} from "../utils/format";
import ColumnChart from "./ColumnChart.vue";

// A biblioteca de gráficos é pesada e só esta tela precisa dela.
const ApexChart = defineAsyncComponent(() => import("vue3-apexcharts"));

const emit = defineEmits<{ error: [message: string]; openAgenda: [] }>();

interface DashboardStats {
  total_appointments: number;
  confirmed_appointments: number;
  completed_appointments: number;
  cancelled_appointments: number;
  no_show_appointments: number;
  total_revenue_cents: number;
  popular_services: { name: string; bookings: number; revenue_cents: number }[];
  daily_bookings: { date: string; bookings: number; revenue_cents: number }[];
  hourly_bookings: { hour: number; bookings: number }[];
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

type Period = "today" | "7d" | "30d" | "all";
const PERIODS: { value: Period; label: string; days: number }[] = [
  { value: "today", label: "Hoje", days: 1 },
  { value: "7d", label: "7 dias", days: 7 },
  { value: "30d", label: "30 dias", days: 30 },
  { value: "all", label: "Tudo", days: 0 },
];

const auth = useAuthStore();
const { width } = useDisplay();
const today = formatDate(new Date());
const period = ref<Period>("30d");
const loadedPeriod = ref<Period>("30d");
const metric = ref<"revenue" | "bookings">("revenue");
const loading = ref(true);
const stats = ref<DashboardStats | null>(null);
const previous = ref<DashboardStats | null>(null);
const trendDays = ref<DashboardStats["daily_bookings"]>([]);
const upcoming = ref<UpcomingAppointment[]>([]);
const loads = ref(0);
const narrow = computed(() => width.value < 600);
let requestId = 0;

const daysOf = (value: Period) =>
  PERIODS.find((item) => item.value === value)?.days ?? 0;

/** `days` dias terminando `endOffset` dias atrás; zero dias significa todo o histórico. */
function fetchStats(days: number, endOffset = 0) {
  const to = addDays(today, -endOffset);
  const query = days ? `?from=${addDays(to, 1 - days)}&to=${to}` : "";
  return apiRequest<DashboardStats>(
    `/admin/appointments/dashboard${query}`,
    {},
    auth.accessToken ?? undefined,
  );
}

async function loadStats() {
  const id = ++requestId;
  const selected = period.value;
  const days = daysOf(selected);
  loading.value = true;
  try {
    const [current, before, week] = await Promise.all([
      fetchStats(days),
      days ? fetchStats(days, days) : null,
      // Um dia só não forma uma evolução: em "Hoje" o gráfico mostra a semana.
      selected === "today" ? fetchStats(7) : null,
    ]);
    if (id !== requestId) return;
    stats.value = current;
    previous.value = before;
    trendDays.value = (week ?? current).daily_bookings;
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
  const days = daysOf(loadedPeriod.value);
  if (!days) return "Todo o histórico, incluindo horários futuros";
  if (
    previous.value &&
    !previous.value.total_appointments &&
    !previous.value.cancelled_appointments
  )
    return "Sem dados do período anterior para comparar";
  return days === 1
    ? "Comparado com ontem"
    : `Comparado com os ${days} dias anteriores`;
});

/** Dias sem atendimento entram como zero; históricos longos viram meses. */
const trend = computed(() => {
  const byDate = new Map(trendDays.value.map((item) => [item.date, item]));
  const days = daysOf(loadedPeriod.value);
  let first = addDays(today, 1 - Math.max(7, days));
  let last = today;
  if (!days) {
    first = trendDays.value[0]?.date ?? first;
    last = trendDays.value.at(-1)?.date ?? last;
  }
  const points = new Map<
    string,
    { label: string; bookings: number; revenue: number }
  >();
  const span =
    (parseDate(last).getTime() - parseDate(first).getTime()) / 86_400_000;
  const monthly = span > 92;
  for (let date = first; date <= last; date = addDays(date, 1)) {
    const key = monthly ? date.slice(0, 7) : date;
    const point = points.get(key) ?? {
      label: monthly
        ? `${date.slice(5, 7)}/${date.slice(0, 4)}`
        : `${date.slice(8)}/${date.slice(5, 7)}`,
      bookings: 0,
      revenue: 0,
    };
    point.bookings += byDate.get(date)?.bookings ?? 0;
    point.revenue += byDate.get(date)?.revenue_cents ?? 0;
    points.set(key, point);
  }
  return { monthly, points: [...points.values()] };
});
const trendTitle = computed(() => {
  const what = metric.value === "revenue" ? "Faturamento" : "Atendimentos";
  return `${what} por ${trend.value.monthly ? "mês" : "dia"}`;
});
const trendNote = computed(() => {
  const days = daysOf(loadedPeriod.value);
  return days ? `Últimos ${Math.max(7, days)} dias` : "Todo o histórico";
});
const trendSeries = computed(() => [
  {
    name: metric.value === "revenue" ? "Faturamento" : "Atendimentos",
    data: trend.value.points.map((point) =>
      metric.value === "revenue" ? point.revenue / 100 : point.bookings,
    ),
  },
]);
// O ApexCharts não resolve variáveis CSS: aqui as cores precisam ser hexadecimais.
const CHART_TEXT = "#aab4c4";
const compactMoney = new Intl.NumberFormat("pt-BR", {
  notation: "compact",
  maximumFractionDigits: 1,
});
const trendOptions = computed<ApexOptions>(() => {
  const money = metric.value === "revenue";
  return {
    chart: {
      type: "area",
      toolbar: { show: false },
      zoom: { enabled: false },
      fontFamily: "Manrope, sans-serif",
      animations: {
        enabled: !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
      },
    },
    colors: ["#6f9ede"],
    dataLabels: { enabled: false },
    stroke: { width: 2, curve: "monotoneCubic", lineCap: "round" },
    fill: {
      type: "solid",
      opacity: 0.14,
    },
    markers: { size: 0, strokeColors: "#0b1734", hover: { size: 5 } },
    grid: { borderColor: "#1c2d4d", padding: { left: 8, right: 8 } },
    xaxis: {
      categories: trend.value.points.map((point) => point.label),
      tickAmount: Math.min(trend.value.points.length - 1, narrow.value ? 4 : 9),
      labels: {
        rotate: 0,
        hideOverlappingLabels: true,
        style: { colors: CHART_TEXT },
      },
      axisBorder: { show: false },
      axisTicks: { show: false },
      crosshairs: { stroke: { color: "#5d8ac4", dashArray: 0 } },
      tooltip: { enabled: false },
    },
    yaxis: {
      min: 0,
      forceNiceScale: true,
      labels: {
        style: { colors: CHART_TEXT },
        formatter: (value) =>
          money
            ? `R$ ${compactMoney.format(value)}`
            : String(Math.round(value)),
      },
    },
    tooltip: {
      theme: "dark",
      y: {
        formatter: (value) =>
          money ? formatMoney(value * 100) : `${value} atendimento(s)`,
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
      color: "#2f9e78",
    },
    {
      label: "Não compareceram",
      value: data.no_show_appointments,
      color: "#c98a2b",
    },
    {
      label: "Confirmados",
      value: data.confirmed_appointments,
      color: "#5b8fd9",
    },
    {
      label: "Cancelados",
      value: data.cancelled_appointments,
      color: "#d8665b",
    },
    ...(pending > 0
      ? [{ label: "Pendentes", value: pending, color: "#8b96a8" }]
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
const hours = computed(() => {
  const items = stats.value?.hourly_bookings ?? [];
  if (!items.length) return [];
  const counts = new Map(items.map((item) => [item.hour, item.bookings]));
  const first = items[0].hour;
  return Array.from({ length: items.at(-1)!.hour - first + 1 }, (_, index) => ({
    label: `${first + index}h`,
    name: `${first + index} horas`,
    value: counts.get(first + index) ?? 0,
  }));
});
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
const hourNote = computed(() => {
  const peak = peakOf(hours.value);
  return peak.length === 1
    ? `Pico às ${peak[0].name.replace(" horas", "h")}`
    : "Início dos atendimentos";
});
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
      <div class="segmented" role="group" aria-label="Período">
        <button
          v-for="item in PERIODS"
          :key="item.value"
          type="button"
          :aria-pressed="period === item.value"
          @click="
            period = item.value;
            loadStats();
          "
        >
          {{ item.label }}
        </button>
      </div>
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
          <!-- Ao atualizar opções, o ApexCharts perde o formato do eixo; a key recria o gráfico. -->
          <ApexChart
            :key="`${loads}-${metric}-${narrow}`"
            type="area"
            height="270"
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
                    <th scope="col">Faturamento</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="point in trend.points" :key="point.label">
                    <th scope="row">{{ point.label }}</th>
                    <td>{{ point.bookings }}</td>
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
            <span class="panel-icon"><v-icon icon="mdi-clock-outline" /></span>
            <div>
              <h2>Horários de pico</h2>
              <p>{{ hourNote }}</p>
            </div>
          </header>
          <p v-if="!hours.length" class="panel-empty">
            Nenhum atendimento no período.
          </p>
          <ColumnChart v-else :items="hours" />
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
  color: #aab4c4;
  font-size: 0.85rem;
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
  color: #aab4c4;
  font-size: 0.8rem;
}
.kpi-label .v-icon {
  color: #6f9ede;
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
  color: #aab4c4;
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
  background: rgba(47, 158, 120, 0.24);
  color: #8fe0b5;
}
.kpi-delta--bad {
  background: rgba(216, 102, 91, 0.22);
  color: #ffb3aa;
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
  color: #aab4c4;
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
  background: rgba(111, 158, 222, 0.16);
}
.ranking-track i {
  display: block;
  height: 100%;
  border-radius: 4px;
  background: #6f9ede;
}
.ranking small {
  min-width: 76px;
  color: #aab4c4;
  font-size: 0.76rem;
  text-align: right;
}
.data-table summary {
  display: inline-flex;
  min-height: 44px;
  align-items: center;
  color: #a9c4e8;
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
  background: #0b1734;
  color: #aab4c4;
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
