<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";

import AppToast from "../components/AppToast.vue";
import { ApiError, apiRequest } from "../services/api";
import { useAuthStore } from "../stores/auth";
import { useAutoDismiss } from "../composables/useAutoDismiss";
import {
  addDays,
  errorText,
  formatDate,
  formatDateLabel,
  formatMoney,
  formatTime,
  parseDate,
  randomId,
  statusLabel,
} from "../utils/format";

interface Service {
  id: string;
  name: string;
  description: string | null;
  price_cents: number;
  duration_minutes: number;
  is_active: boolean;
}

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

interface BookingRules {
  today: string;
  booking_window_days: number;
  min_cancellation_notice_minutes: number;
}

interface AvailabilityResponse {
  date: string;
  duration_minutes: number;
  slots: string[];
  partial_slots: { start_time: string; available_minutes: number }[];
}

const router = useRouter();
const auth = useAuthStore();
const services = ref<Service[]>([]);
const appointments = ref<Appointment[]>([]);
const selectedServiceIds = ref<string[]>([]);
const bookingDate = ref(formatDate(new Date()));
const selectedSlot = ref("");
const notes = ref("");
const availableSlots = ref<string[]>([]);
const partialSlots = ref<AvailabilityResponse["partial_slots"]>([]);
const keptServiceIds = ref<string[]>([]);
const loading = ref(true);
const loadingSlots = ref(false);
const submitting = ref(false);
const errorMessage = ref("");
const successMessage = ref("");
useAutoDismiss([errorMessage, successMessage]);
const editingAppointment = ref<Appointment | null>(null);
const editServiceIds = ref<string[]>([]);
const editNotes = ref("");
const savingEdit = ref(false);

const bookingPanel = ref<HTMLElement | null>(null);
const bookingPanelVisible = ref(false);
const rules = ref<BookingRules>({
  today: formatDate(new Date()),
  booking_window_days: 2,
  min_cancellation_notice_minutes: 60,
});
const dayOptions = computed(() =>
  Array.from({ length: rules.value.booking_window_days + 1 }, (_, index) => {
    const value = addDays(rules.value.today, index);
    const date = parseDate(value);
    const weekday = date
      .toLocaleDateString("pt-BR", { weekday: "short" })
      .replace(".", "");
    return {
      value,
      weekday: ["Hoje", "Amanhã"][index] ?? weekday,
      label: date.toLocaleDateString("pt-BR", {
        day: "2-digit",
        month: "2-digit",
      }),
      fullLabel: date.toLocaleDateString("pt-BR", { dateStyle: "full" }),
    };
  }),
);
const token = () => auth.accessToken ?? undefined;

const selectedServices = computed(() =>
  services.value.filter((service) =>
    selectedServiceIds.value.includes(service.id),
  ),
);
const totalPrice = computed(() =>
  selectedServices.value.reduce(
    (total, service) => total + service.price_cents,
    0,
  ),
);
const totalDuration = computed(() =>
  selectedServices.value.reduce(
    (total, service) => total + service.duration_minutes,
    0,
  ),
);
/** Horários em que cabe tudo e horários em que só cabe parte dos serviços. */
const slotOptions = computed(() =>
  [
    ...availableSlots.value.map((time) => ({ time, minutes: 0 })),
    ...partialSlots.value.map((slot) => ({
      time: slot.start_time,
      minutes: slot.available_minutes,
    })),
  ].sort((a, b) => a.time.localeCompare(b.time)),
);
const partialMinutes = computed(
  () =>
    partialSlots.value.find((slot) => slot.start_time === selectedSlot.value)
      ?.available_minutes ?? 0,
);
const bookedServices = computed(() =>
  partialMinutes.value
    ? selectedServices.value.filter((item) =>
        keptServiceIds.value.includes(item.id),
      )
    : selectedServices.value,
);
const leftOutServices = computed(() =>
  selectedServices.value.filter((item) => !bookedServices.value.includes(item)),
);
const minutesOf = (items: Service[]) =>
  items.reduce((total, item) => total + item.duration_minutes, 0);

function selectSlot(time: string) {
  selectedSlot.value = time;
  keptServiceIds.value = [];
  if (!partialMinutes.value) return;
  let left = partialMinutes.value;
  for (const service of selectedServices.value)
    if (service.duration_minutes <= left) {
      keptServiceIds.value.push(service.id);
      left -= service.duration_minutes;
    }
}

/** Escolher um serviço que não cabe junto com os outros tira os que sobram. */
function toggleKept(service: Service) {
  if (keptServiceIds.value.includes(service.id)) {
    if (keptServiceIds.value.length > 1)
      keptServiceIds.value = keptServiceIds.value.filter(
        (id) => id !== service.id,
      );
    return;
  }
  let left = partialMinutes.value - service.duration_minutes;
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
  services.value.filter((service) => editServiceIds.value.includes(service.id)),
);
const editTotalPrice = computed(() =>
  editServices.value.reduce((total, service) => total + service.price_cents, 0),
);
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
    .map((id) => services.value.find((service) => service.id === id)?.name)
    .filter(Boolean)
    .join(" · ");
}

function statusColor(status: string) {
  return status === "CANCELLED" || status === "NO_SHOW"
    ? "slate"
    : "steel-blue";
}

async function loadDashboard() {
  loading.value = true;
  errorMessage.value = "";
  try {
    const [serviceData, appointmentData, rulesData] = await Promise.all([
      apiRequest<Service[]>("/services", {}, token()),
      apiRequest<Appointment[]>("/appointments/me", {}, token()),
      apiRequest<BookingRules>("/booking-rules", {}, token()),
    ]);
    services.value = serviceData;
    appointments.value = appointmentData;
    rules.value = rulesData;
    bookingDate.value = rulesData.today;
  } catch (error) {
    errorMessage.value =
      errorText(error, "Não foi possível carregar seus dados.");
  } finally {
    loading.value = false;
  }
}

let slotsRequestId = 0;

async function loadAvailability() {
  // Respostas podem chegar fora de ordem; só a última pedida vale.
  const requestId = ++slotsRequestId;
  selectedSlot.value = "";
  availableSlots.value = [];
  partialSlots.value = [];
  keptServiceIds.value = [];
  if (!selectedServiceIds.value.length || !bookingDate.value) return;

  loadingSlots.value = true;
  try {
    const query = new URLSearchParams({ date: bookingDate.value });
    selectedServiceIds.value.forEach((id) => query.append("service_ids", id));
    const data = await apiRequest<AvailabilityResponse>(
      `/availability?${query.toString()}`,
      {},
      token(),
    );
    if (requestId === slotsRequestId) {
      availableSlots.value = data.slots;
      partialSlots.value = data.partial_slots;
    }
  } catch (error) {
    errorMessage.value =
      errorText(error, "Não foi possível consultar os horários.");
  } finally {
    if (requestId === slotsRequestId) loadingSlots.value = false;
  }
}

// A mesma escolha reenviada (toque duplo, rede instável) usa a mesma chave e não duplica a reserva.
let bookingKey = randomId();
watch(
  [selectedServiceIds, bookingDate, selectedSlot, keptServiceIds, notes],
  () => {
    bookingKey = randomId();
  },
);

async function createAppointment() {
  if (submitting.value) return;
  if (!selectedSlot.value || !bookedServices.value.length) return;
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
          date: bookingDate.value,
          start_time: selectedSlot.value,
          service_ids: bookedServices.value.map((item) => item.id),
          notes: bookingNotes(),
        }),
      },
      token(),
    );
    appointments.value = [appointment, ...appointments.value];
    successMessage.value = `Agendado: ${formatDateLabel(appointment.date)} às ${formatTime(appointment.start_time)}.`;
    notes.value = "";
    selectedServiceIds.value = [];
  } catch (error) {
    // Outra pessoa pegou o horário: mostra os que ainda estão livres.
    if (error instanceof ApiError && error.status === 409)
      void loadAvailability();
    errorMessage.value =
      errorText(error, "Não foi possível criar o agendamento.");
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
    void loadAvailability();
  } catch (error) {
    errorMessage.value =
      errorText(error, "Não foi possível cancelar o agendamento.");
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
    editingAppointment.value = null;
  } catch (error) {
    errorMessage.value =
      errorText(error, "Não foi possível atualizar o agendamento.");
  } finally {
    savingEdit.value = false;
  }
}

async function logout() {
  await auth.logout();
  await router.push("/login");
}

function toggleService(id: string) {
  selectedServiceIds.value = selectedServiceIds.value.includes(id)
    ? selectedServiceIds.value.filter((item) => item !== id)
    : [...selectedServiceIds.value, id];
}

function goToBooking() {
  bookingPanel.value?.scrollIntoView({ behavior: "smooth", block: "start" });
}

let panelObserver: IntersectionObserver | undefined;

watch([selectedServiceIds, bookingDate], loadAvailability);
onMounted(() => {
  void loadDashboard();
  panelObserver = new IntersectionObserver(([entry]) => {
    bookingPanelVisible.value = entry.isIntersecting;
  });
  if (bookingPanel.value) panelObserver.observe(bookingPanel.value);
});
onBeforeUnmount(() => panelObserver?.disconnect());
</script>

<template>
  <main class="dashboard-content">
    <AppToast
      :error="errorMessage"
      :success="successMessage"
      @dismiss="
        errorMessage = '';
        successMessage = '';
      "
    />
    <v-container class="dashboard-container">
      <header class="dashboard-intro">
        <div>
          <p class="section-kicker">Área do cliente</p>
          <h1>Olá, {{ auth.user?.full_name.split(" ")[0] }}.</h1>
          <p>Escolha seu próximo horário na barbearia.</p>
        </div>
        <v-btn class="logout-button" variant="text" @click="logout">Sair</v-btn>
      </header>

      <div class="dashboard-grid">
        <section class="dashboard-section services-section">
          <div class="section-heading">
            <div>
              <p class="section-kicker">Catálogo</p>
              <h2>Escolha seus serviços</h2>
            </div>
            <span v-if="selectedServices.length" class="selection-count"
              >{{ selectedServices.length }} selecionado(s)</span
            >
          </div>

          <v-progress-linear
            v-if="loading"
            indeterminate
            color="steel-blue"
            class="loading-line"
            aria-label="Carregando serviços"
          />
          <div v-else-if="!services.length" class="empty-state">
            <v-icon icon="mdi-content-cut" size="28" />
            <p>O catálogo ainda não possui serviços cadastrados.</p>
          </div>
          <div v-else class="service-grid">
            <button
              v-for="service in services"
              :key="service.id"
              class="service-card"
              :class="{
                'service-card--selected': selectedServiceIds.includes(
                  service.id,
                ),
              }"
              :aria-pressed="selectedServiceIds.includes(service.id)"
              :aria-label="`${service.name}, ${service.duration_minutes} minutos, ${formatMoney(service.price_cents)}`"
              type="button"
              @click="toggleService(service.id)"
            >
              <span class="service-check">
                <v-icon
                  :icon="
                    selectedServiceIds.includes(service.id)
                      ? 'mdi-check'
                      : 'mdi-plus'
                  "
                  size="18"
                />
              </span>
              <span class="service-content">
                <strong>{{ service.name }}</strong>
                <small>{{
                  service.description ||
                  "Atendimento personalizado na barbearia."
                }}</small>
                <span class="service-meta">
                  <span>{{ service.duration_minutes }} min</span>
                  <b>{{ formatMoney(service.price_cents) }}</b>
                </span>
              </span>
            </button>
          </div>
        </section>

        <section ref="bookingPanel" class="booking-panel">
          <div class="section-heading">
            <div>
              <p class="section-kicker">Novo horário</p>
              <h2>Agende seu atendimento</h2>
            </div>
          </div>

          <div v-if="!selectedServices.length" class="booking-hint">
            <v-icon icon="mdi-content-cut" size="18" />
            <span>Selecione ao menos um serviço para continuar.</span>
          </div>
          <template v-else>
            <div class="booking-summary">
              <span
                >{{ selectedServices.map((item) => item.name).join(" · ") }} ·
                {{ totalDuration }} min</span
              >
              <strong>{{ formatMoney(totalPrice) }}</strong>
            </div>
            <div class="slot-heading"><span>Dia</span></div>
            <div class="day-grid" role="group" aria-label="Dia do atendimento">
              <button
                v-for="day in dayOptions"
                :key="day.value"
                class="day-button"
                :class="{ 'day-button--selected': bookingDate === day.value }"
                type="button"
                :aria-pressed="bookingDate === day.value"
                :aria-label="day.fullLabel"
                @click="bookingDate = day.value"
              >
                <span>{{ day.weekday }}</span>
                <strong>{{ day.label }}</strong>
              </button>
            </div>
            <div class="slot-heading">
              <span>Horários disponíveis</span>
              <v-progress-circular
                v-if="loadingSlots"
                indeterminate
                size="16"
                width="2"
                color="steel-blue"
                aria-label="Consultando horários"
              />
            </div>
            <div
              v-if="!loadingSlots && !slotOptions.length"
              class="empty-slots"
            >
              Nenhum horário disponível neste dia. Tente outro.
            </div>
            <div v-else class="slot-grid">
              <v-btn
                v-for="slot in slotOptions"
                :key="slot.time"
                class="slot-button"
                :class="{
                  'slot-button--selected': selectedSlot === slot.time,
                  'slot-button--partial': slot.minutes,
                }"
                :aria-pressed="selectedSlot === slot.time"
                :aria-label="
                  slot.minutes
                    ? `${formatTime(slot.time)}, só ${slot.minutes} minutos livres`
                    : formatTime(slot.time)
                "
                variant="outlined"
                @click="selectSlot(slot.time)"
              >
                {{ formatTime(slot.time)
                }}<small v-if="slot.minutes">só {{ slot.minutes }} min</small>
              </v-btn>
            </div>
            <p
              v-if="!loadingSlots && partialSlots.length && !partialMinutes"
              class="partial-legend"
            >
              Nos horários tracejados não cabem todos os serviços: dá para
              marcar só uma parte.
            </p>
            <div v-if="partialMinutes" class="partial-box" role="status">
              <strong
                >Às {{ formatTime(selectedSlot) }} há só
                {{ partialMinutes }} min livres</strong
              >
              <p>
                Seus serviços somam {{ totalDuration }} min. Escolha o que marcar
                agora e combine o restante com o barbeiro, ou escolha um horário
                sem tracejado.
              </p>
              <div class="partial-services" role="group" aria-label="Serviços a marcar">
                <button
                  v-for="service in selectedServices"
                  :key="service.id"
                  type="button"
                  class="partial-service"
                  :class="{
                    'partial-service--selected': keptServiceIds.includes(
                      service.id,
                    ),
                  }"
                  :aria-pressed="keptServiceIds.includes(service.id)"
                  :disabled="service.duration_minutes > partialMinutes"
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
                {{
                  formatMoney(
                    bookedServices.reduce(
                      (total, item) => total + item.price_cents,
                      0,
                    ),
                  )
                }}
              </p>
            </div>
            <v-textarea
              v-model="notes"
              class="dashboard-input"
              label="Observações (opcional)"
              rows="2"
              auto-grow
              maxlength="2000"
              variant="outlined"
            />
            <v-btn
              class="book-button"
              block
              :disabled="!selectedSlot"
              :loading="submitting"
              @click="createAppointment"
            >
              {{
                selectedSlot
                  ? partialMinutes
                    ? `Confirmar ${minutesOf(bookedServices)} min às ${formatTime(selectedSlot)}`
                    : `Confirmar às ${formatTime(selectedSlot)}`
                  : "Escolha um horário"
              }}
            </v-btn>
          </template>
        </section>

        <section class="dashboard-section appointments-section">
          <div class="section-heading">
            <div>
              <p class="section-kicker">Histórico</p>
              <h2>Meus agendamentos</h2>
            </div>
          </div>
          <div
            v-if="!appointments.length && !loading"
            class="empty-state empty-state--compact"
          >
            <p>Você ainda não possui agendamentos.</p>
          </div>
          <div
            v-for="appointment in appointments"
            :key="appointment.id"
            class="appointment-row"
          >
            <div>
              <strong
                >{{ formatDateLabel(appointment.date) }} ·
                {{ formatTime(appointment.start_time) }}</strong
              >
              <span v-if="serviceNames(appointment)">{{
                serviceNames(appointment)
              }}</span>
              <span
                >{{ appointment.total_duration_minutes }} min ·
                {{ formatMoney(appointment.total_price_cents) }}</span
              >
            </div>
            <div class="appointment-actions">
              <v-chip
                size="small"
                :color="statusColor(appointment.status)"
                variant="outlined"
              >
                {{ statusLabel(appointment.status) }}
              </v-chip>
              <template
                v-if="['PENDING', 'CONFIRMED'].includes(appointment.status)"
              >
                <v-btn
                  class="edit-button"
                  variant="text"
                  size="small"
                  @click="openEdit(appointment)"
                >
                  Editar
                </v-btn>
                <v-btn
                  class="cancel-button"
                  variant="text"
                  size="small"
                  @click="cancelAppointment(appointment)"
                >
                  Cancelar
                </v-btn>
              </template>
            </div>
          </div>
        </section>
      </div>
    </v-container>

    <!-- No celular o painel fica abaixo dos serviços: o atalho evita procurar por ele. -->
    <div
      v-if="selectedServices.length && !bookingPanelVisible"
      class="booking-shortcut"
    >
      <span
        ><strong>{{ formatMoney(totalPrice) }}</strong
        >{{ totalDuration }} min</span
      >
      <v-btn class="book-button" @click="goToBooking">Escolher horário</v-btn>
    </div>

    <v-dialog
      :model-value="Boolean(editingAppointment)"
      max-width="520"
      @update:model-value="(open) => !open && (editingAppointment = null)"
    >
      <v-card class="edit-dialog">
        <v-card-title>Atualizar agendamento</v-card-title>
        <v-card-text>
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
            :items="services"
            item-title="name"
            item-value="id"
            multiple
            chips
            variant="outlined"
          />
          <div class="edit-summary">
            <span>{{ editTotalDuration }} minutos</span>
            <strong>{{ formatMoney(editTotalPrice) }}</strong>
          </div>
          <v-textarea
            v-model="editNotes"
            label="Observações (opcional)"
            rows="3"
            variant="outlined"
          />
        </v-card-text>
        <v-card-actions>
          <v-btn variant="text" @click="editingAppointment = null"
            >Voltar</v-btn
          >
          <v-btn
            class="book-button"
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
.dashboard-content {
  min-height: calc(100dvh - 64px);
  background: var(--paper);
  padding: 40px 20px 72px;
}
.dashboard-container {
  max-width: 1180px;
}
.dashboard-intro,
.section-heading,
.appointment-row,
.booking-summary,
.slot-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.dashboard-intro {
  align-items: flex-start;
  margin-bottom: 32px;
}
.dashboard-intro h1,
.section-heading h2 {
  margin: 0;
  color: var(--ink);
  font-family: "Instrument Serif", serif;
  font-weight: 400;
}
.dashboard-intro h1 {
  font-size: clamp(2.3rem, 5vw, 3.5rem);
  line-height: 1;
}
.dashboard-intro p:not(.section-kicker) {
  margin: 12px 0 0;
  color: var(--slate);
}
.section-kicker {
  margin: 0 0 8px;
  color: var(--steel-blue);
  font-size: 0.72rem;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
.section-heading h2 {
  font-size: 2rem;
  line-height: 1.05;
}
.dashboard-section,
.booking-panel {
  border: 1px solid var(--hairline);
  background: var(--surface-white-soft);
  padding: 24px;
  transition:
    border-color var(--motion-fast),
    background-color var(--motion-fast);
}
.dashboard-section:hover {
  border-color: var(--hairline-strong);
}
.booking-panel {
  position: sticky;
  top: 88px;
  border-color: var(--surface-navy-border);
  background: var(--navy-deep);
  color: var(--paper);
}
.booking-panel .section-heading h2,
.booking-panel .section-kicker {
  color: var(--paper);
}
.booking-panel .section-kicker {
  color: var(--steel-blue);
}
.loading-line {
  margin: 24px 0;
}
.selection-count {
  color: var(--slate);
  font-size: 0.82rem;
}
.service-card {
  display: flex;
  width: 100%;
  min-height: 148px;
  gap: 16px;
  padding: 20px;
  border: 1px solid var(--hairline);
  background: transparent;
  color: var(--ink);
  cursor: pointer;
  text-align: left;
  transition:
    border-color var(--motion-fast),
    background-color var(--motion-fast),
    transform var(--motion-fast);
}
.service-card:active {
  transform: scale(0.99);
}
.service-card:hover,
.service-card--selected {
  border-color: var(--steel-blue);
  background: var(--surface-steel-blue-soft);
}
.service-card:focus-visible {
  outline: 2px solid var(--steel-blue);
  outline-offset: 3px;
}
.service-check {
  display: grid;
  width: 28px;
  height: 28px;
  flex: 0 0 28px;
  place-items: center;
  border: 1px solid var(--slate);
  color: var(--steel-blue);
}
.service-card--selected .service-check {
  border-color: var(--steel-blue);
  background: var(--steel-blue);
  color: var(--paper);
}
.service-content {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 8px;
}
.service-content strong {
  font-size: 1rem;
  font-weight: 600;
}
.service-content small,
.appointment-row span {
  color: var(--slate);
  font-size: 0.8rem;
  line-height: 1.5;
}
.service-meta {
  display: flex;
  justify-content: space-between;
  margin-top: auto;
  color: var(--slate);
  font-size: 0.82rem;
}
.service-meta b {
  color: var(--navy);
  font-weight: 600;
}
.appointment-row {
  padding: 18px 0;
  border-bottom: 1px solid var(--hairline);
}
.appointment-row:last-child {
  border-bottom: 0;
}
.appointment-row strong,
.appointment-row span {
  display: block;
}
.appointment-row span {
  margin-top: 5px;
}
.appointment-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.appointment-actions :deep(.v-chip) {
  border-radius: 4px;
}
.cancel-button {
  color: var(--slate);
  text-transform: none;
}
.edit-button {
  color: var(--navy);
  text-transform: none;
}
.booking-hint,
.empty-state,
.empty-slots {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-height: 120px;
  color: var(--slate);
  text-align: center;
}
.empty-state {
  flex-direction: column;
  border: 1px dashed var(--hairline);
}
.empty-state--compact {
  min-height: 80px;
}
.booking-hint {
  min-height: 160px;
  justify-content: flex-start;
}
.booking-summary {
  margin: 24px 0;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--hairline-dark);
  color: var(--slate);
  font-size: 0.85rem;
}
.booking-summary strong {
  color: var(--paper);
  font-size: 1.1rem;
}
.dashboard-input {
  margin-bottom: 18px;
}
.booking-panel :deep(.v-field) {
  color: var(--paper);
}
.booking-panel :deep(.v-label),
.booking-panel :deep(input),
.booking-panel :deep(textarea) {
  color: var(--paper);
}
.booking-panel :deep(.v-field__outline) {
  color: var(--surface-paper-outline-strong);
}
.slot-heading {
  margin: 8px 0 12px;
  color: var(--paper);
  font-size: 0.86rem;
  font-weight: 600;
}
.slot-button {
  border-color: var(--surface-paper-outline) !important;
  border-radius: 4px !important;
  color: var(--paper) !important;
  text-transform: none;
}
.slot-button--selected {
  border-color: var(--color-action) !important;
  background: var(--color-action) !important;
}
.book-button {
  min-height: 48px;
  border-radius: var(--radius-sm) !important;
  background: var(--color-action) !important;
  color: var(--paper) !important;
  text-transform: none;
  transition:
    transform var(--motion-fast),
    background-color var(--motion-fast);
}
.book-button:hover {
  background: var(--color-action-hover) !important;
}
.book-button:active {
  transform: scale(0.98);
}
.logout-button {
  color: var(--steel-blue);
  text-transform: none;
}
.edit-dialog {
  border: 1px solid var(--hairline) !important;
  border-radius: 8px !important;
  background: var(--paper) !important;
}
.edit-dialog-intro {
  margin: 0 0 20px;
  color: var(--slate);
  font-size: 0.88rem;
}
.edit-summary {
  display: flex;
  justify-content: space-between;
  margin: 4px 0 18px;
  color: var(--slate);
}
.edit-summary strong {
  color: var(--navy);
}
@media (max-width: 600px) {
  .dashboard-content {
    padding: 28px 12px 56px;
  }
  .dashboard-intro {
    margin-bottom: 24px;
  }
  .dashboard-intro h1 {
    font-size: 2.25rem;
  }
  .dashboard-section {
    padding: 18px;
  }
  .appointment-row {
    align-items: flex-start;
    flex-direction: column;
  }
  .appointment-actions {
    width: 100%;
    justify-content: space-between;
  }
}

/* Superfície escura compartilhada com o painel administrativo. */
.dashboard-content {
  background: var(--color-ink);
  color: var(--color-paper);
}
.dashboard-intro h1,
.section-heading h2 {
  color: var(--color-paper);
}
.dashboard-intro p:not(.section-kicker),
.selection-count {
  color: var(--color-slate);
}
.dashboard-section,
.booking-panel {
  background: var(--color-navy-deep);
  border-color: rgba(var(--color-slate-rgb), 0.24);
}
.dashboard-section:hover {
  border-color: rgba(var(--color-steel-blue-rgb), 0.6);
}
.service-card {
  border-color: rgba(var(--color-slate-rgb), 0.28);
  color: var(--color-paper);
}
.service-card:hover,
.service-card--selected {
  background: rgba(var(--color-steel-blue-rgb), 0.16);
  border-color: var(--color-steel-blue);
}
.service-content small,
.appointment-row span,
.service-meta,
.cancel-button {
  color: var(--color-slate);
}
.service-meta b,
.edit-button {
  color: var(--color-steel-blue);
}
.appointment-row {
  border-color: rgba(var(--color-paper-rgb), 0.14);
}
.empty-state,
.empty-slots {
  color: var(--color-slate);
}
.edit-dialog {
  background: #ffffff !important;
  border-color: #e2e8f0 !important;
}
.edit-dialog :deep(.v-card-title),
.edit-dialog :deep(.v-label),
.edit-dialog :deep(input),
.edit-dialog :deep(textarea) {
  color: #172033;
}
.edit-dialog-intro,
.edit-summary {
  color: #64748b;
}
.edit-summary strong {
  color: #172033;
}
.booking-panel :deep(.v-field) {
  background: rgba(var(--color-ink-rgb), 0.32);
}

/* A área do cliente também precisa encolher sem depender de larguras
   intrínsecas dos cards e dos controles do Vuetify. */
.dashboard-content,
.dashboard-container,
.dashboard-grid,
.dashboard-grid > .v-col,
.dashboard-section,
.booking-panel,
.service-card,
.service-content,
.appointment-row {
  min-width: 0;
}

.service-content strong,
.service-content small,
.appointment-row strong,
.appointment-row span {
  overflow-wrap: anywhere;
}

@media (max-width: 960px) {
  .dashboard-content {
    width: 100%;
  }

  .dashboard-container {
    width: 100%;
    max-width: none;
    padding-inline: 0;
  }
}

@media (max-width: 600px) {
  .dashboard-content {
    padding: 24px 12px calc(32px + env(safe-area-inset-bottom));
  }

  .dashboard-intro {
    gap: 12px;
    margin-bottom: 24px;
  }

  .dashboard-intro h1 {
    max-width: 100%;
    font-size: 2.15rem;
    overflow-wrap: anywhere;
  }

  .dashboard-section {
    padding: 16px;
  }

  .section-heading h2 {
    font-size: 1.65rem;
  }

  .service-card {
    min-height: 132px;
    padding: 14px;
  }

  .appointment-actions {
    width: 100%;
    flex-wrap: wrap;
    justify-content: flex-start;
  }

  .booking-summary,
  .slot-heading {
    gap: 10px;
  }

  .edit-dialog :deep(.v-card-actions) {
    flex-wrap: wrap;
    gap: 8px;
    padding-inline: 16px;
  }

  .edit-dialog :deep(.v-card-actions) .v-btn {
    flex: 1 1 140px;
  }
}

@media (max-width: 360px) {
  .dashboard-content {
    padding-inline: 8px;
  }

  .service-card {
    gap: 10px;
    padding-inline: 10px;
  }
}

/* Layout: uma coluna na ordem de uso; no desktop, o painel acompanha à direita. */
.dashboard-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 16px;
}

.section-heading {
  margin-bottom: 16px;
}

.booking-panel {
  scroll-margin-top: 80px;
}

@media (min-width: 1100px) {
  .dashboard-grid {
    grid-template-columns: minmax(0, 7fr) minmax(0, 5fr);
    grid-template-rows: auto 1fr;
    gap: 24px;
  }

  .booking-panel {
    grid-row: 1 / span 2;
    grid-column: 2;
    align-self: start;
  }

  .booking-shortcut {
    display: none !important;
  }
}

@media (max-width: 1099px) {
  .booking-panel {
    position: static;
  }

  /* Espaço para o atalho fixo não cobrir o último item. */
  .dashboard-content {
    padding-bottom: calc(96px + env(safe-area-inset-bottom));
  }
}

.service-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 240px), 1fr));
  gap: 12px;
}

.day-grid {
  display: grid;
  grid-auto-columns: minmax(76px, 1fr);
  grid-auto-flow: column;
  gap: 8px;
  margin-bottom: 20px;
  padding: 3px;
  overflow-x: auto;
  scroll-snap-type: x proximity;
}

.day-button {
  display: grid;
  min-height: 60px;
  place-content: center;
  gap: 2px;
  border: 1px solid var(--surface-paper-outline);
  border-radius: 8px;
  background: transparent;
  color: var(--color-paper);
  cursor: pointer;
  scroll-snap-align: start;
  text-align: center;
}

.day-button span {
  font-size: 0.75rem;
  text-transform: capitalize;
}

.day-button--selected {
  border-color: var(--color-steel-blue);
  background: var(--color-action);
}

.day-button:focus-visible {
  outline: 2px solid var(--color-steel-blue);
  outline-offset: 2px;
}

.slot-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(84px, 1fr));
  gap: 8px;
  margin-bottom: 20px;
}

.slot-button--partial {
  border-style: dashed !important;
}
.slot-button--partial :deep(.v-btn__content) {
  flex-direction: column;
  line-height: 1.2;
}
.slot-button--partial small {
  font-size: 0.7rem;
  letter-spacing: 0;
}
.slot-grid .slot-button {
  height: auto;
  min-height: 48px;
}
.partial-legend {
  margin: -8px 0 20px;
  color: var(--color-slate);
  font-size: 0.82rem;
}
.partial-box {
  margin-bottom: 20px;
  padding: 16px;
  border: 1px dashed var(--color-steel-blue);
  border-radius: var(--radius-sm);
  color: var(--paper);
}
.partial-box p {
  margin: 6px 0 12px;
  color: var(--color-slate);
  font-size: 0.86rem;
}
.partial-box .partial-total {
  margin: 12px 0 0;
  color: var(--paper);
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
  border: 1px solid var(--surface-paper-outline);
  border-radius: var(--radius-sm);
  text-align: left;
}
.partial-service span {
  flex: 1;
  min-width: 0;
}
.partial-service--selected {
  border-color: var(--color-steel-blue);
  background: rgba(93, 138, 196, 0.16);
}
.partial-service:disabled {
  opacity: 0.55;
}
.partial-service:focus-visible {
  outline: 2px solid var(--color-steel-blue);
  outline-offset: 2px;
}

.booking-shortcut {
  position: fixed;
  z-index: 5;
  right: 0;
  bottom: 0;
  left: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 12px max(16px, env(safe-area-inset-right))
    calc(12px + env(safe-area-inset-bottom))
    max(16px, env(safe-area-inset-left));
  border-top: 1px solid rgba(var(--color-slate-rgb), 0.3);
  background: var(--color-navy-deep);
}

.booking-shortcut span {
  color: var(--color-slate);
  font-size: 0.8rem;
}

.booking-shortcut strong {
  display: block;
  color: var(--color-paper);
  font-size: 1.05rem;
}

.service-meta b {
  color: #9dbfe9;
}
</style>
