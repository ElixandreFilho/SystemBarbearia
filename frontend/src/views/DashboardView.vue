<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref, watch } from "vue";
import { useRouter } from "vue-router";

import AppToast from "../components/AppToast.vue";
import SchedulePanel from "../components/SchedulePanel.vue";
import ServicesPanel from "../components/ServicesPanel.vue";
import ShopPhoto from "../components/ShopPhoto.vue";
import { useAutoDismiss } from "../composables/useAutoDismiss";
import { useBooking } from "../composables/useBooking";
import { ApiError, apiRequest } from "../services/api";
import { useAuthStore } from "../stores/auth";
import type { Service } from "../types/booking";
import { clearDraft } from "../utils/bookingDraft";
import {
  errorText,
  formatDateLabel,
  formatMoney,
  formatTime,
  parseDate,
  randomId,
  statusLabel,
} from "../utils/format";
import { scrollToPanel } from "../utils/scroll";

interface Appointment {
  id: string;
  date: string;
  start_time: string;
  end_time: string;
  status: string;
  total_price_cents: number;
  total_duration_minutes: number;
  notes: string | null;
  service_ids: string[];
}

const router = useRouter();
const auth = useAuthStore();
const token = () => auth.accessToken ?? undefined;
const booking = reactive(useBooking({ token, allowPartial: true }));
// O horário escolhido antes do login já foi lido; não deve voltar numa próxima visita.
const cameFromDraft = Boolean(booking.time);
clearDraft();

const servicesPanel = ref<InstanceType<typeof ServicesPanel> | null>(null);
const appointments = ref<Appointment[]>([]);
const loadingAppointments = ref(true);
const showHistory = ref(false);
const notes = ref("");
const keptServiceIds = ref<string[]>([]);
const submitting = ref(false);
const errorMessage = ref("");
const successMessage = ref("");
useAutoDismiss([errorMessage, successMessage]);
const editingAppointment = ref<Appointment | null>(null);
const editServiceIds = ref<string[]>([]);
const editNotes = ref("");
const savingEdit = ref(false);

const bookedServices = computed(() =>
  booking.partialMinutes
    ? booking.selectedServices.filter((item) =>
        keptServiceIds.value.includes(item.id),
      )
    : booking.selectedServices,
);
const leftOutServices = computed(() =>
  booking.selectedServices.filter(
    (item) => !bookedServices.value.includes(item),
  ),
);
const minutesOf = (items: Service[]) =>
  items.reduce((total, item) => total + item.duration_minutes, 0);
const priceOf = (items: Service[]) =>
  items.reduce((total, item) => total + item.price_cents, 0);

// Sem espaço para tudo, começa pelos primeiros serviços que cabem.
watch([() => booking.time, () => booking.partialMinutes], () => {
  keptServiceIds.value = [];
  let left = booking.partialMinutes;
  for (const service of booking.selectedServices)
    if (service.duration_minutes <= left) {
      keptServiceIds.value.push(service.id);
      left -= service.duration_minutes;
    }
});

/** Escolher um serviço que não cabe junto com os outros tira os que sobram. */
function toggleKept(service: Service) {
  if (keptServiceIds.value.includes(service.id)) {
    if (keptServiceIds.value.length > 1)
      keptServiceIds.value = keptServiceIds.value.filter(
        (id) => id !== service.id,
      );
    return;
  }
  let left = booking.partialMinutes - service.duration_minutes;
  const kept = [service.id];
  for (const item of bookedServices.value)
    if (item.duration_minutes <= left) {
      kept.push(item.id);
      left -= item.duration_minutes;
    }
  keptServiceIds.value = kept;
}

/** O barbeiro vê nas observações o que ficou para combinar. */
function bookingNotes() {
  const written = notes.value.trim();
  if (!leftOutServices.value.length) return written || undefined;
  const pending = `Também queria: ${leftOutServices.value.map((item) => item.name).join(", ")} (não coube no horário, combinar com o cliente).`;
  return [written.slice(0, 1999 - pending.length), pending]
    .filter(Boolean)
    .join("\n");
}

const editServices = computed(() =>
  booking.services.filter((service) =>
    editServiceIds.value.includes(service.id),
  ),
);
const editTotalPrice = computed(() => priceOf(editServices.value));
const editTotalDuration = computed(() => {
  // Sem trocar os serviços, vale o tempo já combinado para este atendimento.
  const current = editingAppointment.value;
  const unchanged =
    current?.service_ids.length === editServiceIds.value.length &&
    current.service_ids.every((id) => editServiceIds.value.includes(id));
  return current && unchanged
    ? current.total_duration_minutes
    : minutesOf(editServices.value);
});

function serviceNames(appointment: Appointment) {
  return appointment.service_ids
    .map((id) => booking.services.find((service) => service.id === id)?.name)
    .filter(Boolean)
    .join(" · ");
}

const isActive = (item: Appointment) =>
  ["PENDING", "CONFIRMED"].includes(item.status);
const isUpcoming = (item: Appointment) =>
  isActive(item) && item.date >= booking.rules.today;
const upcoming = computed(() =>
  appointments.value
    .filter(isUpcoming)
    .sort((a, b) =>
      `${a.date}${a.start_time}`.localeCompare(`${b.date}${b.start_time}`),
    ),
);
const past = computed(() =>
  appointments.value.filter((item) => !isUpcoming(item)),
);
const listed = computed(() =>
  showHistory.value ? past.value : upcoming.value,
);

function shortDate(value: string) {
  return parseDate(value).toLocaleDateString("pt-BR", {
    day: "2-digit",
    month: "2-digit",
  });
}

async function loadAppointments() {
  try {
    appointments.value = await apiRequest<Appointment[]>(
      "/appointments/me",
      {},
      token(),
    );
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível carregar seus agendamentos.",
    );
  } finally {
    loadingAppointments.value = false;
  }
}

// A mesma escolha reenviada (toque duplo, rede instável) usa a mesma chave e não duplica a reserva.
let bookingKey = randomId();
watch(
  [
    () => booking.serviceIds,
    () => booking.day,
    () => booking.time,
    keptServiceIds,
    notes,
  ],
  () => {
    bookingKey = randomId();
  },
);

async function createAppointment() {
  if (submitting.value) return;
  if (!booking.ready || !bookedServices.value.length) return;
  submitting.value = true;
  errorMessage.value = "";
  successMessage.value = "";
  try {
    const appointment = await apiRequest<Appointment>(
      "/appointments",
      {
        method: "POST",
        headers: { "Idempotency-Key": bookingKey },
        body: JSON.stringify({
          date: booking.day,
          start_time: booking.time,
          service_ids: bookedServices.value.map((item) => item.id),
          notes: bookingNotes(),
        }),
      },
      token(),
    );
    appointments.value = [appointment, ...appointments.value];
    successMessage.value = `Agendado: ${formatDateLabel(appointment.date)} às ${formatTime(appointment.start_time)}.`;
    showHistory.value = false;
    notes.value = "";
    booking.time = "";
    booking.serviceIds = [];
  } catch (error) {
    // Outra pessoa pegou o horário: mostra os que ainda estão livres.
    if (error instanceof ApiError && error.status === 409)
      void booking.refresh();
    errorMessage.value = errorText(
      error,
      "Não foi possível criar o agendamento.",
    );
  } finally {
    submitting.value = false;
  }
}

async function cancelAppointment(appointment: Appointment) {
  if (!window.confirm("Deseja realmente cancelar este agendamento?")) return;
  try {
    await apiRequest<void>(
      `/appointments/${appointment.id}`,
      { method: "DELETE" },
      token(),
    );
    appointment.status = "CANCELLED";
    successMessage.value = "Agendamento cancelado.";
    void booking.refresh();
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível cancelar o agendamento.",
    );
  }
}

function openEdit(appointment: Appointment) {
  editingAppointment.value = appointment;
  editServiceIds.value = [...appointment.service_ids];
  editNotes.value = appointment.notes ?? "";
}

async function updateAppointment() {
  if (!editingAppointment.value || !editServiceIds.value.length) return;
  savingEdit.value = true;
  errorMessage.value = "";
  try {
    const updated = await apiRequest<Appointment>(
      `/appointments/${editingAppointment.value.id}`,
      {
        method: "PATCH",
        body: JSON.stringify({
          service_ids: editServiceIds.value,
          notes: editNotes.value.trim() || undefined,
        }),
      },
      token(),
    );
    appointments.value = appointments.value.map((item) =>
      item.id === updated.id ? updated : item,
    );
    successMessage.value = "Agendamento atualizado com sucesso.";
    void booking.refresh();
    editingAppointment.value = null;
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível atualizar o agendamento.",
    );
  } finally {
    savingEdit.value = false;
  }
}

async function logout() {
  await auth.logout();
  await router.push("/login");
}

// Quem escolheu o horário antes de entrar só precisa confirmar.
watch(
  () => booking.started,
  async () => {
    if (!cameFromDraft) return;
    await nextTick();
    scrollToPanel(servicesPanel.value?.$el, booking.ready ? "end" : "start");
  },
);
onMounted(loadAppointments);
</script>

<template>
  <main class="client-content">
    <AppToast
      :error="errorMessage"
      :success="successMessage"
      @dismiss="
        errorMessage = '';
        successMessage = '';
      "
    />
    <div class="client-container">
      <header class="client-intro">
        <ShopPhoto />
        <div>
          <h1>Olá, {{ auth.user?.full_name.split(" ")[0] }}</h1>
          <p>Escolha seu próximo horário na barbearia.</p>
        </div>
        <v-btn class="secondary-button" @click="logout">Sair</v-btn>
      </header>

      <div class="client-grid">
        <SchedulePanel
          :booking="booking"
          @select="scrollToPanel(servicesPanel?.$el)"
        />

        <ServicesPanel ref="servicesPanel" :booking="booking">
          <div v-if="booking.partialMinutes" class="partial-box" role="status">
            <strong
              >Às {{ formatTime(booking.time) }} há só
              {{ booking.partialMinutes }} min livres</strong
            >
            <p>
              Seus serviços somam {{ booking.totalDuration }} min. Escolha o que
              marcar agora e combine o restante com o barbeiro, ou escolha um
              horário sem tracejado.
            </p>
            <div
              class="partial-services"
              role="group"
              aria-label="Serviços a marcar"
            >
              <button
                v-for="service in booking.selectedServices"
                :key="service.id"
                type="button"
                class="partial-service"
                :class="{
                  'partial-service--selected': keptServiceIds.includes(
                    service.id,
                  ),
                }"
                :aria-pressed="keptServiceIds.includes(service.id)"
                :disabled="service.duration_minutes > booking.partialMinutes"
                @click="toggleKept(service)"
              >
                <v-icon
                  :icon="
                    keptServiceIds.includes(service.id)
                      ? 'mdi-check-circle'
                      : 'mdi-circle-outline'
                  "
                  size="20"
                />
                <span>{{ service.name }}</span>
                <small>{{ service.duration_minutes }} min</small>
              </button>
            </div>
            <p class="partial-total">
              Será marcado: {{ minutesOf(bookedServices) }} min ·
              {{ formatMoney(priceOf(bookedServices)) }}
            </p>
          </div>
          <v-textarea
            v-if="booking.ready"
            v-model="notes"
            class="booking-notes"
            label="Observações (opcional)"
            rows="2"
            auto-grow
            maxlength="2000"
            variant="outlined"
            hide-details
          />
          <div class="client-actions">
            <v-btn
              class="save-button"
              :disabled="!booking.ready"
              :loading="submitting"
              @click="createAppointment"
            >
              {{
                booking.ready
                  ? booking.partialMinutes
                    ? `Confirmar ${minutesOf(bookedServices)} min às ${formatTime(booking.time)}`
                    : `Confirmar às ${formatTime(booking.time)}`
                  : "Confirmar horário"
              }}
            </v-btn>
          </div>
          <p v-if="!booking.ready" class="client-hint">
            Escolha um horário livre e ao menos um serviço para continuar.
          </p>
        </ServicesPanel>

        <section class="panel" aria-labelledby="mine-title">
          <header class="panel-heading">
            <span class="panel-icon" aria-hidden="true"
              ><v-icon icon="mdi-calendar-account"
            /></span>
            <div>
              <h2 id="mine-title">Meus agendamentos</h2>
              <p>Edite ou cancele quando precisar</p>
            </div>
            <div class="segmented" role="group" aria-label="Mostrar">
              <button
                type="button"
                :aria-pressed="!showHistory"
                @click="showHistory = false"
              >
                Próximos
              </button>
              <button
                type="button"
                :aria-pressed="showHistory"
                @click="showHistory = true"
              >
                Histórico
              </button>
            </div>
          </header>

          <v-progress-linear
            v-if="loadingAppointments"
            indeterminate
            color="steel-blue"
            aria-label="Carregando agendamentos"
          />
          <p v-else-if="!listed.length" class="panel-empty">
            {{
              showHistory
                ? "Seus atendimentos anteriores aparecem aqui."
                : "Você não tem horário marcado. Escolha um na agenda."
            }}
          </p>
          <div v-else class="panel-list">
            <article
              v-for="appointment in listed"
              :key="appointment.id"
              class="list-card appointment-row"
            >
              <div class="list-card-time">
                {{ formatTime(appointment.start_time) }}
                <small>{{ shortDate(appointment.date) }}</small>
              </div>
              <div class="list-card-main">
                <strong>{{
                  serviceNames(appointment) || "Atendimento"
                }}</strong>
                <span
                  >{{ appointment.total_duration_minutes }} min ·
                  {{ formatMoney(appointment.total_price_cents) }}</span
                >
                <span
                  class="status-dot"
                  :class="{
                    'status-dot--on': ['CONFIRMED', 'COMPLETED'].includes(
                      appointment.status,
                    ),
                  }"
                  >{{ statusLabel(appointment.status) }}</span
                >
              </div>
              <div v-if="isActive(appointment)" class="appointment-actions">
                <v-btn class="secondary-button" @click="openEdit(appointment)"
                  >Editar</v-btn
                >
                <v-btn
                  class="danger-outline-button"
                  @click="cancelAppointment(appointment)"
                  >Cancelar</v-btn
                >
              </div>
            </article>
          </div>
        </section>
      </div>
    </div>

    <v-dialog
      :model-value="Boolean(editingAppointment)"
      max-width="520"
      @update:model-value="(open) => !open && (editingAppointment = null)"
    >
      <v-card class="edit-dialog">
        <v-card-title>Atualizar agendamento</v-card-title>
        <v-card-text class="dialog-fields">
          <p class="edit-dialog-intro">
            O horário permanece
            {{
              editingAppointment
                ? formatTime(editingAppointment.start_time)
                : ""
            }}. Escolha os serviços desejados.
          </p>
          <v-select
            v-model="editServiceIds"
            label="Serviços"
            :items="booking.services"
            item-title="name"
            item-value="id"
            multiple
            chips
            variant="filled"
            hide-details
          />
          <div class="edit-summary">
            <span>{{ editTotalDuration }} minutos</span>
            <strong>{{ formatMoney(editTotalPrice) }}</strong>
          </div>
          <v-textarea
            v-model="editNotes"
            label="Observações (opcional)"
            rows="3"
            variant="filled"
            hide-details
          />
        </v-card-text>
        <v-card-actions>
          <v-btn class="secondary-button" @click="editingAppointment = null"
            >Voltar</v-btn
          >
          <v-btn
            class="save-button"
            :loading="savingEdit"
            :disabled="!editServiceIds.length"
            @click="updateAppointment"
            >Salvar alteração</v-btn
          >
        </v-card-actions>
      </v-card>
    </v-dialog>
  </main>
</template>

<style scoped>
.booking-notes {
  margin-top: 18px;
}
.appointment-row .list-card-main .status-dot {
  display: inline-flex;
}
.appointment-actions {
  display: flex;
  gap: 8px;
}
.appointment-actions .v-btn {
  min-height: 44px;
}
.edit-dialog-intro {
  margin: 0;
  color: var(--text-soft);
  font-size: 0.88rem;
}
.edit-summary {
  display: flex;
  justify-content: space-between;
  color: var(--text-soft);
}
.edit-summary strong {
  color: var(--color-paper);
}
.partial-box {
  margin-top: 18px;
  padding: 14px;
  border: 1px dashed var(--color-steel-blue);
  border-radius: var(--radius-control);
}
.partial-box p {
  margin: 6px 0 12px;
  color: var(--panel-muted);
  font-size: 0.86rem;
}
.partial-box .partial-total {
  margin: 12px 0 0;
  color: var(--color-paper);
  font-weight: 600;
}
.partial-services {
  display: grid;
  gap: 8px;
}
.partial-service {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 48px;
  padding: 8px 12px;
  border: 1px solid rgba(var(--color-slate-rgb), 0.24);
  border-radius: 9px;
  background: var(--item-bg);
  color: var(--color-paper);
  cursor: pointer;
  text-align: left;
}
.partial-service span {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}
.partial-service--selected {
  border-color: var(--color-steel-blue);
  background: rgba(var(--color-steel-blue-rgb), 0.24);
}
.partial-service:disabled {
  opacity: 0.55;
}
.partial-service:focus-visible {
  outline: 2px solid var(--color-steel-blue);
  outline-offset: 2px;
}
@media (max-width: 600px) {
  .appointment-row .appointment-actions {
    grid-row: 2;
    grid-column: 1 / -1;
  }
  .appointment-actions .v-btn {
    flex: 1;
  }
}
</style>
