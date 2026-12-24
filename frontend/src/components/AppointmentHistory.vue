<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { apiRequest } from "../services/api";
import { useAuthStore } from "../stores/auth";
import {
  errorText,
  formatDateLabel,
  formatMoney,
  formatTime,
  statusLabel,
} from "../utils/format";
import { rangeOf, rangeQuery, type Period } from "../utils/period";
import PeriodPicker from "./PeriodPicker.vue";
import UserAvatar from "./UserAvatar.vue";
import WhatsAppLink from "./WhatsAppLink.vue";

export interface HistoryCustomer {
  customer_id: string;
  customer_name: string;
  customer_phone: string | null;
  customer_avatar_id: string | null;
  customer_completed_count: number;
}

interface HistoryAppointment extends HistoryCustomer {
  id: string;
  service_names: string[];
  date: string;
  start_time: string;
  status: string;
  total_price_cents: number;
}

export type HistoryView = "appointments" | "customers";
const VIEWS: { value: HistoryView; label: string }[] = [
  { value: "appointments", label: "Agendamentos" },
  { value: "customers", label: "Clientes" },
];
const PAGE = 50;

const props = defineProps<{
  initialPeriod: Period;
  initialView: HistoryView;
}>();
const open = defineModel<boolean>({ required: true });
const emit = defineEmits<{ openCustomer: [item: HistoryCustomer] }>();

const auth = useAuthStore();
const period = ref<Period>(props.initialPeriod);
const view = ref<HistoryView>(props.initialView);
const items = ref<HistoryAppointment[]>([]);
const customers = ref<HistoryCustomer[]>([]);
const totals = ref<{
  all: number;
  completed: number;
  customers: number;
} | null>(null);
const hasMore = ref(false);
const loading = ref(false);
const errorMessage = ref("");
let requestId = 0;

function request<T>(path: string) {
  return apiRequest<T>(path, {}, auth.accessToken ?? undefined);
}

async function load(more = false) {
  const id = ++requestId;
  const query = rangeQuery(rangeOf(period.value));
  // Num único dia a ordem é a da agenda; nos demais, o mais recente vem primeiro.
  const order = period.value.kind === "day" ? "asc" : "desc";
  const byCustomer = view.value === "customers";
  loading.value = true;
  errorMessage.value = "";
  if (!more) {
    items.value = [];
    customers.value = [];
    totals.value = null;
    hasMore.value = false;
  }
  try {
    const page = `limit=${PAGE}&offset=${byCustomer ? customers.value.length : items.value.length}`;
    const [people, bookings, stats] = await Promise.all([
      byCustomer
        ? request<HistoryCustomer[]>(
            `/admin/reports/customers?${page}&${query}`,
          )
        : [],
      byCustomer
        ? []
        : request<HistoryAppointment[]>(
            `/admin/appointments?${page}&order=${order}&${query}`,
          ),
      more
        ? null
        : request<{
            total_appointments: number;
            cancelled_appointments: number;
            completed_appointments: number;
            customers: number;
          }>(`/admin/appointments/dashboard?${query}`),
    ]);
    if (id !== requestId) return;
    customers.value = [...customers.value, ...people];
    items.value = [...items.value, ...bookings];
    hasMore.value = people.length + bookings.length === PAGE;
    if (stats)
      totals.value = {
        // O total dos indicadores não inclui os cancelados; a lista, sim.
        all: stats.total_appointments + stats.cancelled_appointments,
        completed: stats.completed_appointments,
        customers: stats.customers,
      };
  } catch (error) {
    if (id === requestId)
      errorMessage.value = errorText(
        error,
        "Não foi possível carregar o histórico.",
      );
  } finally {
    if (id === requestId) loading.value = false;
  }
}

watch(open, () => {
  if (!open.value) return;
  period.value = props.initialPeriod;
  view.value = props.initialView;
});
watch([open, period, view], () => {
  if (open.value) void load();
});

const plural = (count: number, one: string, many: string) =>
  `${count} ${count === 1 ? one : many}`;
const visitsLabel = (count: number) =>
  count
    ? plural(count, "serviço concluído", "serviços concluídos")
    : "Nenhum serviço concluído ainda";
const summary = computed(() => {
  if (!totals.value) return "";
  if (view.value === "customers")
    return plural(totals.value.customers, "cliente", "clientes");
  return `${plural(totals.value.all, "agendamento", "agendamentos")} · ${plural(totals.value.completed, "concluído", "concluídos")}`;
});
const empty = computed(
  () => !loading.value && !items.value.length && !customers.value.length,
);
</script>

<template>
  <v-dialog
    v-model="open"
    max-width="720"
    scrollable
    aria-label="Histórico de atendimentos"
  >
    <v-card class="history">
      <v-card-title class="dialog-title-row">
        <span>Histórico de atendimentos</span>
        <v-btn
          icon="mdi-close"
          variant="text"
          aria-label="Fechar"
          @click="open = false"
        />
      </v-card-title>
      <div class="history-filters">
        <div class="history-views" role="group" aria-label="Mostrar">
          <button
            v-for="option in VIEWS"
            :key="option.value"
            type="button"
            :aria-pressed="view === option.value"
            @click="view = option.value"
          >
            {{ option.label }}
          </button>
        </div>
        <PeriodPicker v-model="period" class="history-period" />
        <p class="history-totals" aria-live="polite">{{ summary || " " }}</p>
      </div>
      <v-card-text class="history-body" tabindex="0" :aria-busy="loading">
        <p v-if="errorMessage" role="alert">{{ errorMessage }}</p>
        <p v-else-if="empty">
          {{
            view === "customers"
              ? "Nenhum cliente neste período."
              : "Nenhum agendamento neste período."
          }}
        </p>
        <article
          v-for="person in customers"
          :key="person.customer_id"
          class="history-item history-item--person"
        >
          <UserAvatar
            class="history-avatar"
            :name="person.customer_name"
            :avatar-id="person.customer_avatar_id"
            :action="`Ver perfil de ${person.customer_name}`"
            @click="emit('openCustomer', person)"
          />
          <div class="history-main">
            <strong>{{ person.customer_name }}</strong>
            <WhatsAppLink
              :phone="person.customer_phone"
              :name="person.customer_name"
            />
          </div>
          <span
            class="history-count"
            :class="{ 'history-count--none': !person.customer_completed_count }"
            :title="visitsLabel(person.customer_completed_count)"
            :aria-label="visitsLabel(person.customer_completed_count)"
            role="img"
            ><v-icon icon="mdi-content-cut" size="14" aria-hidden="true" />{{
              person.customer_completed_count
            }}</span
          >
        </article>
        <article v-for="item in items" :key="item.id" class="history-item">
          <UserAvatar
            class="history-avatar"
            :name="item.customer_name"
            :avatar-id="item.customer_avatar_id"
            :action="`Ver perfil de ${item.customer_name}`"
            @click="emit('openCustomer', item)"
          />
          <div class="history-main">
            <strong>{{ item.customer_name }}</strong>
            <span
              class="history-count"
              :class="{ 'history-count--none': !item.customer_completed_count }"
              ><v-icon icon="mdi-content-cut" size="14" aria-hidden="true" />{{
                visitsLabel(item.customer_completed_count)
              }}</span
            >
            <span>{{ item.service_names.join(" · ") }}</span>
            <WhatsAppLink
              :phone="item.customer_phone"
              :name="item.customer_name"
            />
          </div>
          <div class="history-meta">
            <strong
              >{{ formatDateLabel(item.date) }},
              {{ formatTime(item.start_time) }}</strong
            >
            <span>{{ formatMoney(item.total_price_cents) }}</span>
            <span
              class="history-status"
              :class="`history-status--${item.status.toLowerCase()}`"
              >{{ statusLabel(item.status) }}</span
            >
          </div>
        </article>
        <v-progress-linear
          v-if="loading"
          indeterminate
          color="steel-blue"
          aria-label="Carregando agendamentos"
        />
        <v-btn
          v-if="hasMore"
          class="secondary-button"
          block
          :disabled="loading"
          @click="load(true)"
          >Carregar mais</v-btn
        >
      </v-card-text>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.history-filters {
  display: flex;
  flex: none;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 20px;
  border-bottom: 1px solid rgba(var(--color-slate-rgb), 0.2);
}

.history-views {
  display: grid;
  width: 100%;
  grid-template-columns: repeat(2, 1fr);
  overflow: hidden;
  border: 1px solid rgba(var(--color-steel-blue-rgb), 0.45);
  border-radius: 10px;
}

.history-views button {
  min-height: 44px;
  border: 0;
  background: transparent;
  cursor: pointer;
  color: var(--text-accent-strong);
  font-size: 0.84rem;
  font-weight: 600;
}

.history-views button[aria-pressed="true"] {
  background: var(--color-action);
  color: var(--on-action);
}

.history-views button:focus-visible {
  outline: 2px solid var(--text-accent);
  outline-offset: -3px;
}

.history-period {
  width: 100%;
}

.history-totals {
  flex-basis: 100%;
  margin: 0;
  color: var(--text-soft);
  font-size: 0.82rem;
}

/* Altura estável: a janela não pula ao trocar o período. */
.history-body {
  display: grid;
  min-height: min(420px, 45vh);
  align-content: start;
  gap: 10px;
}

.history-item {
  display: grid;
  grid-template-columns: 44px minmax(0, 1fr) auto;
  align-items: center;
  gap: 14px;
  padding: 12px;
  border: 1px solid rgba(var(--color-steel-blue-rgb), 0.28);
  border-radius: 10px;
  background: var(--item-solid);
}

.history-avatar {
  display: grid;
  width: 44px;
  height: 44px;
  place-items: center;
  border: 2px solid rgba(var(--color-steel-blue-rgb), 0.8);
  border-radius: 50%;
  background: var(--color-action);
  color: var(--on-action);
  font-weight: 700;
}

.history-main,
.history-meta {
  display: grid;
  min-width: 0;
  gap: 4px;
  font-size: 0.82rem;
  overflow-wrap: anywhere;
}

.history-meta {
  justify-items: end;
}

.history-count {
  display: inline-flex;
  width: fit-content;
  align-items: center;
  gap: 5px;
  padding: 2px 9px;
  border-radius: 99px;
  background: rgba(var(--success-rgb), 0.24);
  color: var(--text-success);
  font-size: 0.76rem;
  font-weight: 600;
}

.history-count--none {
  background: rgba(var(--color-slate-rgb), 0.18);
  color: var(--text-note);
}

.history-status {
  color: var(--text-accent);
  font-weight: 600;
}

.history-status--completed {
  color: var(--text-success);
}

.history-status--cancelled {
  color: var(--text-danger);
}

.history-status--no_show {
  color: var(--text-warning);
}

@media (max-width: 600px) {
  .history-filters {
    padding-inline: 16px;
  }

  .history-item:not(.history-item--person) {
    grid-template-columns: 44px minmax(0, 1fr);
  }

  .history-meta {
    display: flex;
    flex-wrap: wrap;
    grid-column: 1 / -1;
    justify-content: space-between;
    gap: 4px 12px;
  }
}

/* Celular deitado: os filtros rolam junto para sobrar espaço para a lista. */
@media (max-height: 480px) {
  .history {
    overflow-y: auto !important;
  }

  .history-body {
    overflow: visible;
    flex: none;
  }
}
</style>
