<script setup lang="ts">
import {
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  watch,
} from "vue";
import { useRouter } from "vue-router";
import { useDisplay } from "vuetify";

import { apiRequest, sendPhoto } from "../services/api";
import { useAuthStore } from "../stores/auth";
import { useShopStore } from "../stores/shop";
import { useWhatsappStore } from "../stores/whatsapp";
import { useAutoDismiss } from "../composables/useAutoDismiss";
import AdminDashboard from "../components/AdminDashboard.vue";
import AppToast from "../components/AppToast.vue";
import CustomerSelect from "../components/CustomerSelect.vue";
import PersonDialog, { type Person } from "../components/PersonDialog.vue";
import ProfileForm from "../components/ProfileForm.vue";
import TemporaryPasswordDialog, {
  type TemporaryAccess,
} from "../components/TemporaryPasswordDialog.vue";
import MessageSettings, {
  type MessageTexts,
} from "../components/MessageSettings.vue";
import PhotoPicker from "../components/PhotoPicker.vue";
import ScheduleConflictsDialog, {
  type ConflictingAppointment,
} from "../components/ScheduleConflictsDialog.vue";
import UserAvatar from "../components/UserAvatar.vue";
import WhatsAppLink from "../components/WhatsAppLink.vue";
import {
  addDays,
  errorText,
  formatDate,
  formatDateLabel,
  formatMoney,
  formatTime,
  parseDate,
  statusLabel,
} from "../utils/format";
import { bookingMessage, temporaryPasswordMessage } from "../utils/messages";
import { formatPhone } from "../utils/phone";

interface Service {
  id: string;
  name: string;
  description: string | null;
  price_cents: number;
  duration_minutes: number;
  is_active: boolean;
}

interface BusinessHour {
  id?: string;
  weekday: number;
  start_time: string;
  end_time: string;
}

interface SpecialDate {
  id: string;
  date: string;
  is_closed: boolean;
  custom_open_time: string | null;
  custom_close_time: string | null;
  label: string | null;
}

interface BlockedSlot {
  id: string;
  date: string;
  start_time: string;
  end_time: string;
  reason: string | null;
}

interface Customer {
  id: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  username: string | null;
  is_active: boolean;
  avatar_id: string | null;
}

interface AdminAppointment {
  id: string;
  customer_id: string;
  customer_name: string;
  customer_phone: string | null;
  customer_avatar_id: string | null;
  service_names: string[];
  service_ids: string[];
  date: string;
  start_time: string;
  end_time: string;
  status: string;
  total_price_cents: number;
  total_duration_minutes: number;
  notes: string | null;
  possible_no_show: boolean;
}

interface ReorderPreview {
  date: string;
  orderedIds: string[];
  moved: AdminAppointment;
  fromTime: string;
  toTime: string;
  affected: {
    appointment: AdminAppointment;
    fromTime: string;
    toTime: string;
  }[];
}

interface ShopSettings extends MessageTexts {
  id: number;
  name: string;
  timezone: string;
  capacity: number;
  booking_window_days: number;
  min_cancellation_notice_minutes: number;
  no_show_grace_minutes: number;
  slot_granularity_minutes: number;
  lunch_start: string | null;
  lunch_end: string | null;
}

interface DayForm {
  weekday: number;
  label: string;
  intervals: { start: string; end: string }[];
}

const router = useRouter();
const auth = useAuthStore();
const shop = useShopStore();
const whatsapp = useWhatsappStore();
const services = ref<Service[]>([]);
const customers = ref<Customer[]>([]);
const appointments = ref<AdminAppointment[]>([]);
const specialDates = ref<SpecialDate[]>([]);
const blockedSlots = ref<BlockedSlot[]>([]);
const days = ref<DayForm[]>(
  [
    "Segunda-feira",
    "Terça-feira",
    "Quarta-feira",
    "Quinta-feira",
    "Sexta-feira",
    "Sábado",
    "Domingo",
  ].map((label, weekday) => ({ weekday, label, intervals: [] })),
);
const form = ref({
  id: "",
  name: "",
  description: "",
  price: "",
  duration: "30",
});
const loading = ref(true);
const saving = ref(false);
const savingHours = ref(false);
const loadingAppointments = ref(false);
const APPOINTMENTS_PAGE = 50;
const hasMoreAppointments = ref(false);
let appointmentsRequestId = 0;
let customersRequestId = 0;
const creatingAppointment = ref(false);
const adminSection = ref("appointments");
const moreMenuOpen = ref(false);
const calendarDate = ref(formatDate(new Date()));
const clientsPanelOpen = ref(false);
const appointmentsListView = ref(false);
const manualPanelRef = ref<HTMLElement | null>(null);
const appointmentServiceFilter = ref("");
const draggedAppointmentId = ref<string | null>(null);
const dragOverAppointmentId = ref<string | null>(null);
const reorderPreview = ref<ReorderPreview | null>(null);
const savingReorder = ref(false);
const shopSettings = ref<ShopSettings | null>(null);
const settingsForm = ref({
  name: "",
  timezone: "",
  booking_days: "7",
  min_cancellation_notice_minutes: "60",
  no_show_grace_minutes: "30",
  slot_granularity_minutes: "30",
});
const lunchForm = ref({ enabled: true, start: "12:00", end: "14:00" });
const savingLunch = ref(false);
const savingSettings = ref(false);
const savingCustomer = ref(false);
const customerSearch = ref("");
const CUSTOMERS_PAGE = 50;
const generatingPassword = ref(false);
const loadingCustomers = ref(false);
const hasMoreCustomers = ref(false);
const customerPanelRef = ref<HTMLElement | null>(null);
const servicePanelRef = ref<HTMLElement | null>(null);
const customerFormKey = ref(0);
/** Vai para o servidor só ao salvar; indefinida quando não mudou. */
const customerPhoto = ref<Blob | null>();
const customerAvatarId = computed(
  () =>
    customers.value.find((item) => item.id === customerForm.value.id)
      ?.avatar_id,
);
const savingShopPhoto = ref(false);
const customerForm = ref({
  id: "",
  full_name: "",
  phone: "",
  username: "",
  email: "",
});
const temporaryAccess = ref<TemporaryAccess | null>(null);
const temporaryAccessMessage = computed(() =>
  temporaryAccess.value
    ? temporaryPasswordMessage(
        temporaryAccess.value.full_name,
        temporaryAccess.value.password,
        shop.name,
      )
    : "",
);
const savingException = ref(false);
const exceptionMode = ref<"day" | "slot">("day");
const scheduleConflicts = ref<ConflictingAppointment[]>([]);
const conflictsOpen = ref(false);
const specialDateForm = ref({
  date: formatDate(new Date()),
  end_date: "",
  label: "",
  is_closed: true,
  custom_open_time: "",
  custom_close_time: "",
});
const blockedSlotForm = ref({
  date: formatDate(new Date()),
  start_time: "12:00",
  end_time: "14:00",
  reason: "",
});
const filterDate = ref(formatDate(new Date()));
const filterStatus = ref("");
const manualDate = ref(formatDate(new Date()));
const manualCustomerId = ref("");
const manualCustomer = ref<Customer | null>(null);
const manualServiceIds = ref<string[]>([]);
const manualDuration = ref("");
const manualSlot = ref("");
const manualSlots = ref<string[]>([]);
const manualOccupiedSlots = ref<string[]>([]);
const replacementDialogOpen = ref(false);
const replacementSlot = ref("");
const replacementAppointments = ref<AdminAppointment[]>([]);
const manualNotes = ref("");
const dialogDate = ref(formatDate(new Date()));
const dialogCustomerId = ref("");
const dialogServiceIds = ref<string[]>([]);
const dialogDuration = ref("");
const dialogSlot = ref("");
const dialogSlots = ref<string[]>([]);
const dialogSlotNotice = ref("");
const dialogNotes = ref("");
let manualSlotsRequestId = 0;
let dialogSlotsRequestId = 0;
const appointmentDialog = ref<AdminAppointment | null>(null);
const appointmentDialogOpen = ref(false);
const appointmentDialogEditMode = ref(false);
const reschedulePreview = ref<{
  appointment: AdminAppointment;
  date: string;
  time: string;
} | null>(null);
const errorMessage = ref("");
const successMessage = ref("");
useAutoDismiss([errorMessage, successMessage]);
const { width, height } = useDisplay();
// Sete colunas não cabem em celulares, nem deitados: neles o calendário mostra um dia por vez.
const singleDayCalendar = computed(
  () => width.value < 768 || (height.value < 500 && width.value < 1000),
);
const swipeStartX = ref<number | null>(null);
const swipeAppointmentId = ref<string | null>(null);
const swipeOffset = ref(0);
const pendingAction = ref<{
  type: "complete" | "cancel" | "no-show";
  appointment: AdminAppointment;
} | null>(null);
const processingAction = ref(false);
const token = () => auth.accessToken ?? undefined;
const requiredRule = (value: unknown) =>
  Boolean(String(value ?? "").trim()) || "Campo obrigatório";
const positiveNumberRule = (value: unknown) =>
  Number(value) > 0 || "Informe um valor válido";

const primaryNavItems = [
  {
    key: "appointments",
    label: "Agenda",
    icon: "mdi-calendar-month-outline",
  },
  { key: "dashboard", label: "Dashboard", icon: "mdi-view-dashboard-outline" },
  { key: "customers", label: "Clientes", icon: "mdi-account-group-outline" },
  { key: "services", label: "Serviços", icon: "mdi-content-cut" },
];
const moreNavItems = [
  { key: "hours", label: "Horários", icon: "mdi-clock-outline" },
  { key: "exceptions", label: "Exceções", icon: "mdi-calendar-alert-outline" },
  { key: "settings", label: "Configurações", icon: "mdi-cog-outline" },
];

const editing = () => Boolean(form.value.id);
const activeServices = () =>
  services.value.filter((service) => service.is_active);
const serviceOptionTitle = (service: Service) =>
  `${service.name} · ${formatMoney(service.price_cents)}`;
/** Cancelado sai da lista e do calendário; só aparece quando o filtro pede. */
const visibleAppointments = computed(() =>
  appointments.value.filter(
    (appointment) =>
      (filterStatus.value === "CANCELLED" ||
        appointment.status !== "CANCELLED") &&
      (!appointmentServiceFilter.value ||
        appointment.service_names.includes(appointmentServiceFilter.value)),
  ),
);
const activeCalendarStatuses = ["PENDING", "CONFIRMED", "COMPLETED", "NO_SHOW"];
const isActive = (appointment: AdminAppointment) =>
  ["PENDING", "CONFIRMED"].includes(appointment.status);
const canComplete = (appointment: AdminAppointment) =>
  appointment.status === "CONFIRMED" &&
  appointment.date <= formatDate(new Date());

const calendarDays = computed(() => {
  const base = new Date(`${calendarDate.value}T12:00:00`);
  const mondayOffset = (base.getDay() + 6) % 7;
  base.setDate(base.getDate() - mondayOffset);
  return Array.from({ length: 7 }, (_, index) => {
    const date = new Date(base);
    date.setDate(base.getDate() + index);
    const key = formatDate(date);
    return {
      key,
      day: date
        .toLocaleDateString("pt-BR", { weekday: "short" })
        .replace(".", ""),
      number: date.getDate(),
      month: date
        .toLocaleDateString("pt-BR", { month: "short" })
        .replace(".", ""),
      isToday: key === formatDate(new Date()),
    };
  });
});
const boardDays = computed(() =>
  singleDayCalendar.value
    ? calendarDays.value.filter((day) => day.key === calendarDate.value)
    : calendarDays.value,
);
const CELL_MINUTES = 30;
const toMinutes = (value: string) =>
  Number(value.slice(0, 2)) * 60 + Number(value.slice(3, 5));
const toTime = (minutes: number) =>
  `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
// Cobre o expediente configurado e qualquer atendimento marcado fora dele.
const calendarTimes = computed(() => {
  const intervals = [
    ...days.value.flatMap((day) => day.intervals),
    ...specialDates.value.flatMap((item) =>
      item.custom_open_time && item.custom_close_time
        ? [{ start: item.custom_open_time, end: item.custom_close_time }]
        : [],
    ),
    ...appointments.value.map((item) => ({
      start: item.start_time,
      end: item.end_time,
    })),
  ].filter((item) => item.start && item.end);
  const first = Math.min(8 * 60, ...intervals.map((i) => toMinutes(i.start)));
  const last = Math.max(18 * 60, ...intervals.map((i) => toMinutes(i.end)));
  const start = Math.floor(first / CELL_MINUTES) * CELL_MINUTES;
  return Array.from(
    { length: Math.ceil((last - start) / CELL_MINUTES) },
    (_, index) => toTime(start + index * CELL_MINUTES),
  );
});
const calendarRangeLabel = computed(() => {
  const first = calendarDays.value[0];
  const last = calendarDays.value[6];
  return `${first.number} ${first.month} — ${last.number} ${last.month}`;
});

function shiftCalendar(days: number) {
  calendarDate.value = addDays(calendarDate.value, days);
  loadAppointments();
}

function setAppointmentsView(listView: boolean) {
  if (listView !== appointmentsListView.value)
    filterDate.value = listView ? calendarDate.value : "";
  if (!listView) filterStatus.value = "";
  appointmentsListView.value = listView;
  loadAppointments();
}

async function startNewAppointment() {
  manualCustomerId.value = "";
  manualCustomer.value = null;
  manualServiceIds.value = [];
  manualDuration.value = "";
  manualDate.value = appointmentsListView.value
    ? filterDate.value || formatDate(new Date())
    : calendarDate.value;
  manualSlot.value = "";
  manualSlots.value = [];
  manualOccupiedSlots.value = [];
  manualNotes.value = "";
  await scrollToPanel(() => manualPanelRef.value);
}

async function scrollToPanel(panel: () => HTMLElement | null) {
  await nextTick();
  panel()?.scrollIntoView({ behavior: "smooth", block: "start" });
}

function openNewAppointment(date: string, slot: string) {
  appointmentDialog.value = null;
  appointmentDialogEditMode.value = false;
  dialogDate.value = date;
  dialogCustomerId.value = "";
  dialogServiceIds.value = [];
  dialogDuration.value = "";
  dialogSlot.value = slot;
  dialogSlots.value = [slot];
  dialogSlotNotice.value = "";
  dialogNotes.value = "";
  appointmentDialogOpen.value = true;
}

function openAppointmentDetails(appointment: AdminAppointment) {
  appointmentDialog.value = appointment;
  appointmentDialogEditMode.value = false;
  appointmentDialogOpen.value = true;
}

function editAppointmentFromDialog() {
  if (!appointmentDialog.value) return;
  const appointment = appointmentDialog.value;
  dialogCustomerId.value = appointment.customer_id;
  // Serviço desativado não pode ser salvo de novo: fica fora da seleção.
  dialogServiceIds.value = (appointment.service_ids ?? []).filter((id) =>
    activeServices().some((service) => service.id === id),
  );
  dialogDuration.value = String(appointment.total_duration_minutes);
  dialogDate.value = appointment.date;
  dialogSlot.value = formatTime(appointment.start_time);
  dialogSlots.value = [dialogSlot.value];
  dialogNotes.value = appointment.notes ?? "";
  appointmentDialogEditMode.value = true;
  void loadDialogSlots();
}

function cancelAppointmentDialogEdit() {
  appointmentDialogEditMode.value = false;
}

function appointmentsAt(date: string, time: string) {
  const cell = toMinutes(time);
  return visibleAppointments.value.filter((appointment) => {
    const start = toMinutes(appointment.start_time);
    return (
      appointment.date === date &&
      start >= cell &&
      start < cell + CELL_MINUTES &&
      activeCalendarStatuses.includes(appointment.status)
    );
  });
}

function overlapping(
  items: AdminAppointment[],
  date: string,
  time: string,
  minutes: number,
) {
  const start = toMinutes(time);
  return items.filter(
    (appointment) =>
      appointment.date === date &&
      isActive(appointment) &&
      toMinutes(appointment.start_time) < start + minutes &&
      toMinutes(appointment.end_time) > start,
  );
}

function isCalendarSlotOccupied(date: string, time: string) {
  return overlapping(appointments.value, date, time, CELL_MINUTES).length > 0;
}

/** O calendário não oferece horário que já passou: a API recusaria. */
const now = ref(new Date());
const clock = window.setInterval(() => (now.value = new Date()), 30_000);
onBeforeUnmount(() => window.clearInterval(clock));

function isPastSlot(date: string, time: string) {
  const today = formatDate(now.value);
  return (
    date < today ||
    (date === today && time < now.value.toTimeString().slice(0, 5))
  );
}

const manualSlotOptions = computed(() =>
  [...new Set([...manualSlots.value, ...manualOccupiedSlots.value])].sort(),
);

function isManualSlotOccupied(slot: string) {
  return manualOccupiedSlots.value.includes(slot);
}

async function selectManualSlot(slot: string) {
  if (!isManualSlotOccupied(slot)) {
    replacementAppointments.value = [];
    manualSlot.value = slot;
    return;
  }
  // A lista na tela pode ser de outro dia: consulta a data escolhida no formulário.
  const minutes = Number(manualDuration.value);
  try {
    const sameDay = await apiRequest<AdminAppointment[]>(
      `/admin/appointments?date=${manualDate.value}`,
      {},
      token(),
    );
    const conflicts = overlapping(sameDay, manualDate.value, slot, minutes);
    if (!conflicts.length) {
      errorMessage.value = "Este horário mudou. Escolha novamente.";
      await loadManualSlots();
      return;
    }
    replacementSlot.value = slot;
    replacementAppointments.value = conflicts;
    replacementDialogOpen.value = true;
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível consultar o horário.",
    );
  }
}

function cancelReplacement() {
  replacementDialogOpen.value = false;
  replacementSlot.value = "";
  replacementAppointments.value = [];
}

function confirmReplacement() {
  manualSlot.value = replacementSlot.value;
  replacementDialogOpen.value = false;
}

function movableAppointments(date: string) {
  return appointments.value
    .filter(
      (appointment) =>
        appointment.date === date &&
        ["PENDING", "CONFIRMED"].includes(appointment.status),
    )
    .sort((a, b) =>
      `${a.start_time}-${a.id}`.localeCompare(`${b.start_time}-${b.id}`),
    );
}

function prepareReorder(date: string, sourceId: string, targetId: string) {
  const queue = movableAppointments(date);
  const sourceIndex = queue.findIndex((item) => item.id === sourceId);
  const targetIndex = queue.findIndex((item) => item.id === targetId);
  if (sourceIndex < 0 || targetIndex < 0 || sourceIndex === targetIndex) return;
  const slots = queue.map((item) => item.start_time);
  const [moved] = queue.splice(sourceIndex, 1);
  queue.splice(targetIndex, 0, moved);
  const affected = queue
    .map((appointment, index) => ({
      appointment,
      fromTime: appointment.start_time,
      toTime: slots[index],
    }))
    .filter(
      (item) =>
        item.fromTime !== item.toTime && item.appointment.id !== moved.id,
    );
  reorderPreview.value = {
    date,
    orderedIds: queue.map((item) => item.id),
    moved,
    fromTime: slots[sourceIndex],
    toTime: slots[targetIndex],
    affected,
  };
}

function startAppointmentDrag(event: DragEvent, appointment: AdminAppointment) {
  if (!["PENDING", "CONFIRMED"].includes(appointment.status)) {
    event.preventDefault();
    return;
  }
  draggedAppointmentId.value = appointment.id;
  dragOverAppointmentId.value = appointment.id;
  event.dataTransfer?.setData("text/plain", appointment.id);
  if (event.dataTransfer) event.dataTransfer.effectAllowed = "move";
}

function overAppointmentDrag(event: DragEvent, appointment: AdminAppointment) {
  if (
    draggedAppointmentId.value &&
    appointment.date ===
      appointments.value.find((item) => item.id === draggedAppointmentId.value)
        ?.date
  ) {
    event.preventDefault();
    dragOverAppointmentId.value = appointment.id;
  }
}

function dropAppointment(event: DragEvent, appointment: AdminAppointment) {
  event.preventDefault();
  if (draggedAppointmentId.value)
    prepareReorder(
      appointment.date,
      draggedAppointmentId.value,
      appointment.id,
    );
  draggedAppointmentId.value = null;
  dragOverAppointmentId.value = null;
}

function overCalendarCell(event: DragEvent) {
  if (draggedAppointmentId.value) event.preventDefault();
}

function dropCalendarCell(event: DragEvent, date: string, time: string) {
  event.preventDefault();
  const appointment = appointments.value.find(
    (item) => item.id === draggedAppointmentId.value,
  );
  if (
    appointment &&
    (appointment.date !== date ||
      appointment.start_time.slice(0, 5) !== time) &&
    !appointmentsAt(date, time).length
  ) {
    reschedulePreview.value = { appointment, date, time };
  }
  endAppointmentDrag();
}

async function confirmReschedule() {
  if (!reschedulePreview.value) return;
  const preview = reschedulePreview.value;
  savingReorder.value = true;
  try {
    await apiRequest<AdminAppointment>(
      `/admin/appointments/${preview.appointment.id}`,
      {
        method: "PATCH",
        body: JSON.stringify({
          date: preview.date,
          start_time: preview.time,
          service_ids: preview.appointment.service_ids,
          notes: preview.appointment.notes ?? undefined,
        }),
      },
      token(),
    );
    successMessage.value = `${preview.appointment.customer_name} foi realocado para ${preview.time}.`;
    reschedulePreview.value = null;
    await loadAppointments();
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível realocar o agendamento.",
    );
  } finally {
    savingReorder.value = false;
  }
}

function endAppointmentDrag() {
  draggedAppointmentId.value = null;
  dragOverAppointmentId.value = null;
}

function prepareAccessibleMove(
  appointment: AdminAppointment,
  direction: -1 | 1,
) {
  const queue = movableAppointments(appointment.date);
  const index = queue.findIndex((item) => item.id === appointment.id);
  const target = queue[index + direction];
  if (target) prepareReorder(appointment.date, appointment.id, target.id);
}

async function confirmReorder() {
  if (!reorderPreview.value || savingReorder.value) return;
  savingReorder.value = true;
  try {
    const updated = await apiRequest<AdminAppointment[]>(
      "/admin/appointments/reorder",
      {
        method: "POST",
        body: JSON.stringify({
          date: reorderPreview.value.date,
          appointment_ids: reorderPreview.value.orderedIds,
        }),
      },
      token(),
    );
    const updatedById = new Map(
      updated.map((appointment) => [appointment.id, appointment]),
    );
    appointments.value = appointments.value.map(
      (appointment) => updatedById.get(appointment.id) ?? appointment,
    );
    successMessage.value = "Ordem dos agendamentos atualizada.";
    reorderPreview.value = null;
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível reorganizar os agendamentos.",
    );
    await loadAppointments();
  } finally {
    savingReorder.value = false;
  }
}

function openCustomerBooking(customer: Customer) {
  manualCustomerId.value = customer.id;
  manualCustomer.value = customer;
  manualDate.value = calendarDate.value;
  clientsPanelOpen.value = false;
  adminSection.value = "appointments";
  void loadManualSlots();
  void scrollToPanel(() => manualPanelRef.value);
}

function resetForm() {
  form.value = { id: "", name: "", description: "", price: "", duration: "30" };
}

function selectAdminSection(section: string) {
  adminSection.value = section;
  moreMenuOpen.value = false;
  window.scrollTo({ top: 0 });
}

function editService(service: Service) {
  form.value = {
    id: service.id,
    name: service.name,
    description: service.description ?? "",
    price: (service.price_cents / 100).toFixed(2).replace(".", ","),
    duration: String(service.duration_minutes),
  };
  void scrollToPanel(() => servicePanelRef.value);
}

function resetCustomerForm() {
  customerPhoto.value = undefined;
  // Remonta os campos para não sobrar aviso de "obrigatório" no formulário limpo.
  customerFormKey.value += 1;
  customerForm.value = {
    id: "",
    full_name: "",
    phone: "",
    username: "",
    email: "",
  };
}

function editCustomer(customer: Customer) {
  customerPhoto.value = undefined;
  customerForm.value = {
    id: customer.id,
    full_name: customer.full_name,
    phone: formatPhone(customer.phone),
    username: customer.username ?? "",
    email: customer.email ?? "",
  };
  void scrollToPanel(() => customerPanelRef.value);
}

async function loadCustomers(append = false) {
  const requestId = ++customersRequestId;
  loadingCustomers.value = true;
  try {
    const query = new URLSearchParams({
      limit: String(CUSTOMERS_PAGE),
      offset: String(append ? customers.value.length : 0),
    });
    if (customerSearch.value.trim())
      query.set("search", customerSearch.value.trim());
    const page = await apiRequest<Customer[]>(
      `/admin/customers?${query}`,
      {},
      token(),
    );
    if (requestId !== customersRequestId) return;
    customers.value = append ? [...customers.value, ...page] : page;
    hasMoreCustomers.value = page.length === CUSTOMERS_PAGE;
  } catch (error) {
    if (requestId === customersRequestId)
      errorMessage.value = errorText(
        error,
        "Não foi possível carregar os clientes.",
      );
  } finally {
    if (requestId === customersRequestId) loadingCustomers.value = false;
  }
}

let customerSearchTimer: ReturnType<typeof setTimeout> | undefined;
watch(customerSearch, () => {
  clearTimeout(customerSearchTimer);
  customerSearchTimer = setTimeout(() => loadCustomers(), 300);
});
onBeforeUnmount(() => clearTimeout(customerSearchTimer));

/** Os dados já foram salvos: uma falha aqui não desfaz o cadastro, só avisa. */
async function saveCustomerPhoto(id: string) {
  if (customerPhoto.value === undefined) return;
  try {
    const saved = await sendPhoto<Customer>(
      `/admin/customers/${id}/avatar`,
      customerPhoto.value,
      token(),
    );
    customers.value = customers.value.map((customer) =>
      customer.id === id ? saved : customer,
    );
  } catch (error) {
    errorMessage.value = `Os dados foram salvos, mas a foto não. ${errorText(error, "")}`;
  }
}

async function saveShopPhoto(photo: Blob | null | undefined) {
  if (photo === undefined) return;
  savingShopPhoto.value = true;
  try {
    const { avatar_id } = await sendPhoto<{ avatar_id: string | null }>(
      "/admin/shop/avatar",
      photo,
      token(),
    );
    shop.setPhoto(avatar_id);
    successMessage.value = photo
      ? "Foto da barbearia atualizada."
      : "Foto da barbearia removida.";
  } catch (error) {
    errorMessage.value = errorText(error, "Não foi possível salvar a foto.");
  } finally {
    savingShopPhoto.value = false;
  }
}

async function saveCustomer() {
  errorMessage.value = "";
  if (!customerForm.value.full_name.trim()) {
    errorMessage.value = "Informe o nome completo do cliente.";
    return;
  }
  if (!customerForm.value.phone.trim()) {
    errorMessage.value = "Informe o telefone do cliente com DDD.";
    return;
  }
  savingCustomer.value = true;
  try {
    const payload: Record<string, string | null> = {
      full_name: customerForm.value.full_name.trim(),
      phone: customerForm.value.phone.trim(),
      username: customerForm.value.username.trim() || null,
      email: customerForm.value.email.trim() || null,
    };
    const body = JSON.stringify(payload);
    if (customerForm.value.id) {
      const saved = await apiRequest<Customer>(
        `/admin/customers/${customerForm.value.id}`,
        { method: "PATCH", body },
        token(),
      );
      customers.value = customers.value.map((customer) =>
        customer.id === saved.id ? saved : customer,
      );
      await saveCustomerPhoto(saved.id);
      if (!errorMessage.value) successMessage.value = "Cliente atualizado.";
    } else {
      const created = await apiRequest<{
        customer: Customer;
        temporary_password: string;
      }>("/admin/customers", { method: "POST", body }, token());
      customers.value = [created.customer, ...customers.value];
      await saveCustomerPhoto(created.customer.id);
      showTemporaryPassword(created.customer, created.temporary_password);
    }
    resetCustomerForm();
  } catch (error) {
    errorMessage.value = errorText(error, "Não foi possível salvar o cliente.");
  } finally {
    savingCustomer.value = false;
  }
}

function showTemporaryPassword(
  { full_name, phone }: Pick<Customer, "full_name" | "phone">,
  password: string,
) {
  temporaryAccess.value = { full_name, phone, password };
}

async function generatePassword(id: string) {
  const customer = customers.value.find((item) => item.id === id);
  if (!customer) return;
  if (
    !window.confirm(
      `Gerar uma nova senha para ${customer.full_name}? A senha atual deixa de funcionar.`,
    )
  )
    return;
  generatingPassword.value = true;
  try {
    const { temporary_password } = await apiRequest<{
      temporary_password: string;
    }>(
      `/admin/customers/${id}/temporary-password`,
      { method: "POST" },
      token(),
    );
    showTemporaryPassword(customer, temporary_password);
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível gerar a nova senha.",
    );
  } finally {
    generatingPassword.value = false;
  }
}

async function deactivateCustomer(customer: Customer) {
  if (!window.confirm(`Desativar o cadastro de ${customer.full_name}?`)) return;
  try {
    await apiRequest<void>(
      `/admin/customers/${customer.id}`,
      { method: "DELETE" },
      token(),
    );
    customer.is_active = false;
    customers.value = [...customers.value];
    successMessage.value = "Cliente desativado.";
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível desativar o cliente.",
    );
  }
}

const timezoneOptions = computed(() => [
  ...new Set([
    "America/Fortaleza",
    "America/Sao_Paulo",
    "America/Bahia",
    "America/Recife",
    "America/Belem",
    "America/Manaus",
    "America/Cuiaba",
    "America/Porto_Velho",
    "America/Rio_Branco",
    "America/Noronha",
    ...(settingsForm.value.timezone ? [settingsForm.value.timezone] : []),
  ]),
]);

async function loadAdminData() {
  loading.value = true;
  try {
    const [serviceData, hourData, settingsData, specialData, blockedData] =
      await Promise.all([
        apiRequest<Service[]>("/admin/services", {}, token()),
        apiRequest<BusinessHour[]>("/admin/business-hours", {}, token()),
        apiRequest<ShopSettings>("/admin/settings", {}, token()),
        apiRequest<SpecialDate[]>("/admin/special-dates", {}, token()),
        apiRequest<BlockedSlot[]>("/admin/blocked-slots", {}, token()),
      ]);
    services.value = serviceData;
    specialDates.value = specialData;
    blockedSlots.value = blockedData;
    shopSettings.value = settingsData;
    settingsForm.value = {
      name: settingsData.name,
      timezone: settingsData.timezone,
      // O servidor guarda os dias depois de hoje; na tela, hoje também conta.
      booking_days: String(settingsData.booking_window_days + 1),
      min_cancellation_notice_minutes: String(
        settingsData.min_cancellation_notice_minutes,
      ),
      no_show_grace_minutes: String(settingsData.no_show_grace_minutes),
      slot_granularity_minutes: String(settingsData.slot_granularity_minutes),
    };
    fillLunchForm(settingsData);
    days.value.forEach((day) => {
      day.intervals = hourData
        .filter((hour) => hour.weekday === day.weekday)
        .map((hour) => ({
          start: formatTime(hour.start_time),
          end: formatTime(hour.end_time),
        }));
    });
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível carregar a área administrativa.",
    );
  } finally {
    loading.value = false;
  }
}

async function loadAppointments(append = false) {
  const requestId = ++appointmentsRequestId;
  loadingAppointments.value = true;
  try {
    const query = new URLSearchParams();
    if (!appointmentsListView.value) {
      query.set("from", calendarDays.value[0].key);
      query.set("to", calendarDays.value[6].key);
      query.set("limit", "500");
    } else if (filterDate.value) {
      query.set("date", filterDate.value);
    } else {
      query.set("order", "desc");
      query.set("limit", String(APPOINTMENTS_PAGE));
      if (append) query.set("offset", String(appointments.value.length));
    }
    if (filterStatus.value) query.set("status", filterStatus.value);
    const page = await apiRequest<AdminAppointment[]>(
      `/admin/appointments?${query}`,
      {},
      token(),
    );
    if (requestId !== appointmentsRequestId) return;
    appointments.value = append ? [...appointments.value, ...page] : page;
    hasMoreAppointments.value =
      appointmentsListView.value &&
      !filterDate.value &&
      page.length === APPOINTMENTS_PAGE;
  } catch (error) {
    if (requestId === appointmentsRequestId)
      errorMessage.value = errorText(
        error,
        "Não foi possível carregar os agendamentos.",
      );
  } finally {
    if (requestId === appointmentsRequestId) loadingAppointments.value = false;
  }
}

function servicesDuration(ids: string[]) {
  return services.value
    .filter((service) => ids.includes(service.id))
    .reduce((total, service) => total + service.duration_minutes, 0);
}

function validDuration(value: string) {
  const minutes = Number(value);
  return Number.isInteger(minutes) && minutes >= 1 && minutes <= 1440;
}

function durationHint(ids: string[], value: string) {
  if (!ids.length) return "Escolha os serviços para preencher.";
  if (!validDuration(value)) return "Informe de 1 a 1440 minutos.";
  const standard = servicesDuration(ids);
  return Number(value) === standard
    ? "Tempo dos serviços. Mude se este cliente precisar de mais ou menos."
    : `Só para este atendimento. O tempo normal é ${standard} min.`;
}

// Trocar os serviços volta ao tempo padrão; digitar a duração consulta a agenda após uma pausa.
function changeManualServices() {
  const total = servicesDuration(manualServiceIds.value);
  manualDuration.value = total ? String(total) : "";
  void loadManualSlots();
}

function changeDialogServices() {
  const total = servicesDuration(dialogServiceIds.value);
  dialogDuration.value = total ? String(total) : "";
  void loadDialogSlots();
}

let manualDurationTimer = 0;
let dialogDurationTimer = 0;
function scheduleManualSlots() {
  window.clearTimeout(manualDurationTimer);
  manualDurationTimer = window.setTimeout(loadManualSlots, 400);
}
function scheduleDialogSlots() {
  window.clearTimeout(dialogDurationTimer);
  dialogDurationTimer = window.setTimeout(() => {
    if (validDuration(dialogDuration.value)) void loadDialogSlots();
  }, 400);
}
onBeforeUnmount(() => {
  window.clearTimeout(manualDurationTimer);
  window.clearTimeout(dialogDurationTimer);
});

async function loadManualSlots() {
  const requestId = ++manualSlotsRequestId;
  manualSlot.value = "";
  manualSlots.value = [];
  manualOccupiedSlots.value = [];
  replacementSlot.value = "";
  replacementAppointments.value = [];
  if (
    !manualDate.value ||
    !manualServiceIds.value.length ||
    !validDuration(manualDuration.value)
  )
    return;
  try {
    const query = new URLSearchParams({ date: manualDate.value });
    manualServiceIds.value.forEach((id) => query.append("service_ids", id));
    query.set("duration_minutes", manualDuration.value);
    const availability = await apiRequest<{
      slots: string[];
      occupied_slots: string[];
    }>(`/availability?${query.toString()}`, {}, token());
    if (requestId !== manualSlotsRequestId) return;
    manualSlots.value = [...new Set(availability.slots)];
    manualOccupiedSlots.value = [...new Set(availability.occupied_slots ?? [])];
  } catch (error) {
    if (requestId !== manualSlotsRequestId) return;
    errorMessage.value = errorText(
      error,
      "Não foi possível consultar os horários.",
    );
  }
}

async function loadDialogSlots() {
  const requestId = ++dialogSlotsRequestId;
  const requestedSlot = dialogSlot.value;
  dialogSlot.value = "";
  dialogSlots.value = [];
  dialogSlotNotice.value = "";
  if (!dialogDate.value || !dialogServiceIds.value.length) {
    if (requestId === dialogSlotsRequestId && requestedSlot) {
      dialogSlot.value = requestedSlot;
      dialogSlots.value = [requestedSlot];
    }
    return;
  }
  try {
    const query = new URLSearchParams({ date: dialogDate.value });
    dialogServiceIds.value.forEach((id) => query.append("service_ids", id));
    if (validDuration(dialogDuration.value))
      query.set("duration_minutes", dialogDuration.value);
    if (appointmentDialog.value?.id) {
      query.set("exclude_appointment_id", appointmentDialog.value.id);
    }
    const availability = await apiRequest<{
      slots: string[];
      occupied_slots: string[];
    }>(`/availability?${query.toString()}`, {}, token());
    if (requestId !== dialogSlotsRequestId) return;
    const original = appointmentDialog.value;
    const free = availability.slots.map(formatTime);
    // O horário atual do próprio agendamento continua válido mesmo se já começou.
    if (original && original.date === dialogDate.value)
      free.push(formatTime(original.start_time));
    dialogSlots.value = [...new Set(free)].sort();
    if (dialogSlots.value.includes(requestedSlot))
      dialogSlot.value = requestedSlot;
    else if (original && requestedSlot)
      errorMessage.value =
        "O horário anterior não está livre com essa escolha. Selecione outro.";
    else if (!original && !dialogSlots.value.length)
      dialogSlotNotice.value = `Não há horários livres em ${formatDateLabel(dialogDate.value)} com essa duração. Feche e escolha outro dia no calendário.`;
    else if (!original && requestedSlot)
      dialogSlotNotice.value = `O atendimento não cabe às ${requestedSlot}. Escolha outro horário acima.`;
  } catch (error) {
    if (requestId !== dialogSlotsRequestId) return;
    errorMessage.value = errorText(
      error,
      "Não foi possível consultar os horários.",
    );
    if (requestedSlot) {
      dialogSlots.value = [requestedSlot];
      dialogSlot.value = requestedSlot;
    }
  }
}

function resetManualAppointmentForm() {
  manualCustomerId.value = "";
  manualCustomer.value = null;
  manualServiceIds.value = [];
  manualDuration.value = "";
  manualDate.value = formatDate(new Date());
  manualSlot.value = "";
  manualSlots.value = [];
  manualOccupiedSlots.value = [];
  replacementSlot.value = "";
  replacementAppointments.value = [];
  manualNotes.value = "";
  manualSlotsRequestId += 1;
}

function resetDialogAppointmentForm() {
  dialogCustomerId.value = "";
  dialogServiceIds.value = [];
  dialogDuration.value = "";
  dialogDate.value = formatDate(new Date());
  dialogSlot.value = "";
  dialogSlots.value = [];
  dialogNotes.value = "";
  dialogSlotsRequestId += 1;
}

async function createManualAppointment() {
  if (
    !manualCustomerId.value ||
    !manualServiceIds.value.length ||
    !validDuration(manualDuration.value) ||
    !manualSlot.value
  ) {
    errorMessage.value =
      "Preencha cliente, serviço, duração e horário para continuar.";
    return false;
  }
  creatingAppointment.value = true;
  try {
    await apiRequest<AdminAppointment>(
      "/admin/appointments",
      {
        method: "POST",
        body: JSON.stringify({
          customer_id: manualCustomerId.value,
          date: manualDate.value,
          start_time: manualSlot.value,
          service_ids: manualServiceIds.value,
          duration_minutes: Number(manualDuration.value),
          notes: manualNotes.value.trim() || undefined,
          replace_appointment_ids: replacementAppointments.value.length
            ? replacementAppointments.value.map((appointment) => appointment.id)
            : undefined,
        }),
      },
      token(),
    );
    successMessage.value = "Agendamento criado para o cliente.";
    resetManualAppointmentForm();
    await loadAppointments();
    return true;
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível criar o agendamento.",
    );
    return false;
  } finally {
    creatingAppointment.value = false;
  }
}

async function submitAppointmentDialog() {
  if (
    !dialogCustomerId.value ||
    !dialogServiceIds.value.length ||
    !validDuration(dialogDuration.value) ||
    !dialogSlot.value
  ) {
    errorMessage.value =
      "Preencha cliente, serviço, duração e horário para continuar.";
    return;
  }
  creatingAppointment.value = true;
  let saved = false;
  try {
    const isEditing = Boolean(appointmentDialog.value?.id);
    await apiRequest<AdminAppointment>(
      isEditing
        ? `/admin/appointments/${appointmentDialog.value?.id}`
        : "/admin/appointments",
      {
        method: isEditing ? "PATCH" : "POST",
        body: JSON.stringify({
          customer_id: dialogCustomerId.value,
          date: dialogDate.value,
          start_time: dialogSlot.value,
          service_ids: dialogServiceIds.value,
          duration_minutes: Number(dialogDuration.value),
          notes: dialogNotes.value.trim() || null,
        }),
      },
      token(),
    );
    successMessage.value = isEditing
      ? "Agendamento atualizado."
      : "Agendamento criado para o cliente.";
    saved = true;
    resetDialogAppointmentForm();
    await loadAppointments();
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível salvar o agendamento.",
    );
  } finally {
    creatingAppointment.value = false;
  }
  if (saved) appointmentDialogOpen.value = false;
}

async function cancelAdminAppointment(appointment: AdminAppointment) {
  pendingAction.value = { type: "cancel", appointment };
}

async function completeAppointment(appointment: AdminAppointment) {
  pendingAction.value = { type: "complete", appointment };
}

async function confirmPendingAction() {
  if (!pendingAction.value) return;
  const action = pendingAction.value;
  pendingAction.value = null;
  processingAction.value = true;
  try {
    if (action.type === "cancel") {
      await apiRequest<AdminAppointment>(
        `/admin/appointments/${action.appointment.id}/cancel`,
        {
          method: "PATCH",
          body: JSON.stringify({ reason: "Cancelado pelo administrador" }),
        },
        token(),
      );
      successMessage.value = "Agendamento cancelado e horário liberado.";
    } else if (action.type === "no-show") {
      await apiRequest<AdminAppointment>(
        `/admin/appointments/${action.appointment.id}/no-show`,
        { method: "PATCH" },
        token(),
      );
      successMessage.value = "Agendamento marcado como “Não compareceu”.";
    } else {
      await apiRequest<AdminAppointment>(
        `/admin/appointments/${action.appointment.id}/complete`,
        { method: "PATCH" },
        token(),
      );
      successMessage.value = "Serviço concluído.";
    }
    await loadAppointments();
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível atualizar o agendamento.",
    );
  } finally {
    processingAction.value = false;
  }
}

async function deleteCancelledAppointment(appointment: AdminAppointment) {
  if (appointment.status !== "CANCELLED") return;
  if (
    !window.confirm(
      `Excluir definitivamente o agendamento cancelado de ${appointment.customer_name}?`,
    )
  )
    return;
  processingAction.value = true;
  try {
    await apiRequest<void>(
      `/admin/appointments/${appointment.id}`,
      {
        method: "DELETE",
      },
      token(),
    );
    successMessage.value = "Agendamento excluído da lista.";
    await loadAppointments();
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível excluir o agendamento.",
    );
  } finally {
    processingAction.value = false;
  }
}

function markNoShow(appointment: AdminAppointment) {
  pendingAction.value = { type: "no-show", appointment };
}

const pendingActionText = computed(() => {
  const action = pendingAction.value;
  if (!action) return { title: "", message: "" };
  const name = action.appointment.customer_name;
  return {
    cancel: {
      title: "Cancelar agendamento?",
      message: `Deseja cancelar o agendamento de ${name}? O cliente será avisado por e-mail, se tiver um cadastrado.`,
    },
    complete: {
      title: "Serviço concluído?",
      message: `Confirma que o serviço de ${name} foi concluído?`,
    },
    "no-show": {
      title: "Cliente não compareceu?",
      message: `Confirma que ${name} não compareceu? O valor sai do faturamento previsto.`,
    },
  }[action.type];
});

function beginAppointmentSwipe(
  event: PointerEvent,
  appointment: AdminAppointment,
) {
  if ((event.target as HTMLElement).closest("button, input, select, textarea"))
    return;
  swipeStartX.value = event.clientX;
  swipeAppointmentId.value = appointment.id;
  swipeOffset.value = 0;
  (event.currentTarget as HTMLElement).setPointerCapture?.(event.pointerId);
}

function moveAppointmentSwipe(
  event: PointerEvent,
  appointment: AdminAppointment,
) {
  if (swipeStartX.value === null || swipeAppointmentId.value !== appointment.id)
    return;
  const distance = event.clientX - swipeStartX.value;
  swipeOffset.value = Math.max(-140, Math.min(140, distance));
}

async function finishAppointmentSwipe(appointment: AdminAppointment) {
  if (swipeStartX.value === null || swipeAppointmentId.value !== appointment.id)
    return;
  const distance = swipeOffset.value;
  swipeStartX.value = null;
  swipeAppointmentId.value = null;
  swipeOffset.value = 0;
  if (Math.abs(distance) < SWIPE_TRIGGER || !isActive(appointment)) return;
  if (distance > 0) cancelAdminAppointment(appointment);
  else if (canComplete(appointment)) completeAppointment(appointment);
  else errorMessage.value = completeBlockedText(appointment);
}

const SWIPE_TRIGGER = 90;

/** Para a esquerda conclui; para a direita cancela. */
function swipeDirection(appointment: AdminAppointment) {
  if (swipeAppointmentId.value !== appointment.id || !isActive(appointment))
    return "";
  if (swipeOffset.value > 8) return "cancel";
  if (swipeOffset.value < -8)
    return canComplete(appointment) ? "complete" : "blocked";
  return "";
}

function completeBlockedText(appointment: AdminAppointment) {
  return `O serviço só pode ser concluído no dia do atendimento (${formatDateLabel(appointment.date)}).`;
}

async function saveService() {
  const price = Number(form.value.price.replace(",", "."));
  const duration = Number(form.value.duration);
  if (!form.value.name.trim()) {
    errorMessage.value = "Preencha o nome do serviço.";
    return;
  }
  if (!Number.isFinite(price) || price <= 0) {
    errorMessage.value = "Informe um preço válido para o serviço.";
    return;
  }
  if (!Number.isFinite(duration) || duration <= 0) {
    errorMessage.value = "Informe uma duração válida para o serviço.";
    return;
  }
  saving.value = true;
  errorMessage.value = "";
  successMessage.value = "";
  const payload = {
    name: form.value.name.trim(),
    description: form.value.description.trim() || undefined,
    price_cents: Math.round(price * 100),
    duration_minutes: duration,
  };
  try {
    const saved = await apiRequest<Service>(
      form.value.id ? `/admin/services/${form.value.id}` : "/admin/services",
      {
        method: form.value.id ? "PATCH" : "POST",
        body: JSON.stringify(payload),
      },
      token(),
    );
    if (form.value.id) {
      services.value = services.value.map((service) =>
        service.id === saved.id ? saved : service,
      );
    } else {
      services.value = [...services.value, saved].sort((a, b) =>
        a.name.localeCompare(b.name),
      );
    }
    successMessage.value = form.value.id
      ? "Serviço atualizado."
      : "Serviço criado.";
    resetForm();
  } catch (error) {
    errorMessage.value = errorText(error, "Não foi possível salvar o serviço.");
  } finally {
    saving.value = false;
  }
}

async function deactivateService(service: Service) {
  if (!window.confirm(`Desativar o serviço “${service.name}”?`)) return;
  try {
    await apiRequest<void>(
      `/admin/services/${service.id}`,
      { method: "DELETE" },
      token(),
    );
    service.is_active = false;
    successMessage.value = "Serviço desativado.";
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível desativar o serviço.",
    );
  }
}

function addInterval(day: DayForm) {
  const previousEnd = day.intervals.at(-1)?.end;
  const lunch = lunchForm.value;
  if (!previousEnd)
    day.intervals.push({
      start: "08:00",
      end: lunch.enabled && lunch.start > "08:00" ? lunch.start : "18:00",
    });
  else if (lunch.enabled && previousEnd <= lunch.end && lunch.end < "18:00")
    day.intervals.push({ start: lunch.end, end: "18:00" });
  else day.intervals.push({ start: previousEnd, end: "" });
}

function businessHoursProblem(): string {
  for (const day of days.value) {
    const sorted = [...day.intervals].sort((a, b) =>
      a.start.localeCompare(b.start),
    );
    for (const [index, interval] of sorted.entries()) {
      if (!interval.start || !interval.end)
        return `${day.label}: preencha o início e o fim de cada período.`;
      if (interval.start >= interval.end)
        return `${day.label}: o início precisa ser antes do fim.`;
      if (index && interval.start < sorted[index - 1].end)
        return `${day.label}: há períodos sobrepostos.`;
    }
  }
  return "";
}

async function saveBusinessHours() {
  const problem = businessHoursProblem();
  if (problem) {
    errorMessage.value = problem;
    return;
  }
  savingHours.value = true;
  errorMessage.value = "";
  try {
    const payload = days.value.flatMap((day) =>
      day.intervals.map((interval) => ({
        weekday: day.weekday,
        start_time: `${interval.start}:00`,
        end_time: `${interval.end}:00`,
      })),
    );
    await apiRequest<BusinessHour[]>(
      "/admin/business-hours",
      { method: "PUT", body: JSON.stringify(payload) },
      token(),
    );
    successMessage.value = "Horários de funcionamento atualizados.";
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível salvar os horários.",
    );
  } finally {
    savingHours.value = false;
  }
}

interface SpecialPeriod extends SpecialDate {
  end_date: string;
}

/** Dias seguidos com a mesma exceção aparecem juntos: o recesso é uma linha só. */
const specialPeriods = computed(() => {
  const periods: SpecialPeriod[] = [];
  for (const item of specialDates.value) {
    const last = periods[periods.length - 1];
    if (
      last &&
      addDays(last.end_date, 1) === item.date &&
      last.is_closed === item.is_closed &&
      last.label === item.label &&
      last.custom_open_time === item.custom_open_time &&
      last.custom_close_time === item.custom_close_time
    )
      last.end_date = item.date;
    else periods.push({ ...item, end_date: item.date });
  }
  return periods;
});

function periodLabel(item: { date: string; end_date: string }) {
  return item.date === item.end_date
    ? formatDateLabel(item.date)
    : `${formatDateLabel(item.date)} a ${formatDateLabel(item.end_date)}`;
}

const conflictMessage = (appointment: ConflictingAppointment) =>
  bookingMessage(
    "cancellation",
    shopSettings.value?.cancellation_message,
    appointment,
    shop.name,
  );

/** Clientes que continuam marcados em horários fechados. */
async function loadConflicts() {
  try {
    scheduleConflicts.value = await apiRequest<ConflictingAppointment[]>(
      "/admin/schedule-conflicts",
      {},
      token(),
    );
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível conferir os clientes já marcados.",
    );
  }
}

/** Abre a lista só quando a exceção recém-salva atinge alguém. */
async function warnConflicts(from: string, to: string) {
  await loadConflicts();
  conflictsOpen.value = scheduleConflicts.value.some(
    (item) => item.date >= from && item.date <= to,
  );
}

function conflictsChanged() {
  void loadConflicts();
  void loadAppointments();
}

function messagesSaved(texts: MessageTexts) {
  if (shopSettings.value)
    shopSettings.value = {
      ...shopSettings.value,
      reminder_message: texts.reminder_message,
      cancellation_message: texts.cancellation_message,
    };
  successMessage.value = "Mensagens atualizadas.";
}

async function createSpecialDate() {
  const { date, end_date } = specialDateForm.value;
  const end = end_date || date;
  if (!date || end < date) {
    errorMessage.value = date
      ? "A data final deve ser igual ou posterior à inicial."
      : "Informe a data.";
    return;
  }
  errorMessage.value = "";
  savingException.value = true;
  try {
    const saved = await apiRequest<SpecialDate[]>(
      "/admin/special-dates/period",
      {
        method: "POST",
        body: JSON.stringify({
          date,
          end_date: end,
          label: specialDateForm.value.label.trim() || undefined,
          is_closed: specialDateForm.value.is_closed,
          custom_open_time: specialDateForm.value.is_closed
            ? undefined
            : `${specialDateForm.value.custom_open_time}:00`,
          custom_close_time: specialDateForm.value.is_closed
            ? undefined
            : `${specialDateForm.value.custom_close_time}:00`,
        }),
      },
      token(),
    );
    specialDates.value = [
      ...specialDates.value.filter(
        (item) => item.date < date || item.date > end,
      ),
      ...saved,
    ].sort((a, b) => a.date.localeCompare(b.date));
    specialDateForm.value.end_date = "";
    successMessage.value =
      saved.length > 1
        ? `Exceção cadastrada em ${saved.length} dias.`
        : "Data especial cadastrada.";
    await warnConflicts(date, end);
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível cadastrar a data especial.",
    );
  } finally {
    savingException.value = false;
  }
}

async function removeSpecialDate(item: SpecialPeriod) {
  if (!window.confirm(`Remover a exceção de ${periodLabel(item)}?`))
    return;
  try {
    await apiRequest<void>(
      `/admin/special-dates?from=${item.date}&to=${item.end_date}`,
      { method: "DELETE" },
      token(),
    );
    specialDates.value = specialDates.value.filter(
      (entry) => entry.date < item.date || entry.date > item.end_date,
    );
    successMessage.value = "Data especial removida.";
    await loadConflicts();
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível remover a data especial.",
    );
  }
}

async function createBlockedSlot() {
  savingException.value = true;
  try {
    const saved = await apiRequest<BlockedSlot>(
      "/admin/blocked-slots",
      {
        method: "POST",
        body: JSON.stringify({
          date: blockedSlotForm.value.date,
          start_time: `${blockedSlotForm.value.start_time}:00`,
          end_time: `${blockedSlotForm.value.end_time}:00`,
          reason: blockedSlotForm.value.reason.trim() || undefined,
        }),
      },
      token(),
    );
    blockedSlots.value = [...blockedSlots.value, saved].sort((a, b) =>
      `${a.date}${a.start_time}`.localeCompare(`${b.date}${b.start_time}`),
    );
    successMessage.value = "Bloqueio de horário cadastrado.";
    await warnConflicts(saved.date, saved.date);
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível cadastrar o bloqueio.",
    );
  } finally {
    savingException.value = false;
  }
}

async function removeBlockedSlot(item: BlockedSlot) {
  if (!window.confirm(`Remover o bloqueio de ${formatDateLabel(item.date)}?`))
    return;
  try {
    await apiRequest<void>(
      `/admin/blocked-slots/${item.id}`,
      { method: "DELETE" },
      token(),
    );
    blockedSlots.value = blockedSlots.value.filter(
      (entry) => entry.id !== item.id,
    );
    successMessage.value = "Bloqueio removido.";
    await loadConflicts();
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível remover o bloqueio.",
    );
  }
}

function fillLunchForm(settings: ShopSettings) {
  lunchForm.value = {
    enabled: Boolean(settings.lunch_start),
    start: settings.lunch_start ? formatTime(settings.lunch_start) : "12:00",
    end: settings.lunch_end ? formatTime(settings.lunch_end) : "14:00",
  };
}

async function saveLunch() {
  const { enabled, start, end } = lunchForm.value;
  if (enabled && (!start || !end || start >= end)) {
    errorMessage.value =
      "Almoço: preencha o início e o fim, com o início antes do fim.";
    return;
  }
  savingLunch.value = true;
  errorMessage.value = "";
  try {
    const saved = await apiRequest<ShopSettings>(
      "/admin/settings",
      {
        method: "PATCH",
        body: JSON.stringify({
          lunch_start: enabled ? `${start}:00` : null,
          lunch_end: enabled ? `${end}:00` : null,
        }),
      },
      token(),
    );
    shopSettings.value = saved;
    fillLunchForm(saved);
    successMessage.value = enabled
      ? "Horário de almoço atualizado."
      : "Pausa para o almoço desligada.";
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível salvar o horário de almoço.",
    );
  } finally {
    savingLunch.value = false;
  }
}

async function saveShopSettings() {
  savingSettings.value = true;
  try {
    const saved = await apiRequest<ShopSettings>(
      "/admin/settings",
      {
        method: "PATCH",
        body: JSON.stringify({
          name: settingsForm.value.name.trim(),
          timezone: settingsForm.value.timezone.trim(),
          booking_window_days: Number(settingsForm.value.booking_days) - 1,
          min_cancellation_notice_minutes: Number(
            settingsForm.value.min_cancellation_notice_minutes,
          ),
          no_show_grace_minutes: Number(
            settingsForm.value.no_show_grace_minutes,
          ),
          slot_granularity_minutes: Number(
            settingsForm.value.slot_granularity_minutes,
          ),
        }),
      },
      token(),
    );
    shopSettings.value = saved;
    settingsForm.value.name = saved.name;
    shop.setName(saved.name);
    successMessage.value = "Dados da barbearia atualizados.";
  } catch (error) {
    errorMessage.value = errorText(
      error,
      "Não foi possível salvar as configurações.",
    );
  } finally {
    savingSettings.value = false;
  }
}

const personPreview = ref<Person | null>(null);

/** O agendamento traz nome e foto; o contato é buscado ao abrir. */
async function showAppointmentCustomer(
  appointment: Pick<
    AdminAppointment,
    "customer_id" | "customer_name" | "customer_avatar_id"
  >,
) {
  const id = appointment.customer_id;
  personPreview.value = {
    id,
    full_name: appointment.customer_name,
    avatar_id: appointment.customer_avatar_id,
  };
  try {
    const customer = await apiRequest<Customer>(
      `/admin/customers/${id}`,
      {},
      token(),
    );
    if (personPreview.value?.id === id) personPreview.value = customer;
  } catch (error) {
    if (personPreview.value?.id === id) personPreview.value = null;
    errorMessage.value = errorText(
      error,
      "Não foi possível abrir o perfil do cliente.",
    );
  }
}

/** Lembrete ou aviso de cancelamento. Não há mensagem para o que já passou. */
function appointmentMessage(appointment: AdminAppointment) {
  const cancelled = appointment.status === "CANCELLED";
  if (appointment.date < formatDate(new Date())) return undefined;
  if (!cancelled && !isActive(appointment)) return undefined;
  return cancelled
    ? conflictMessage(appointment)
    : bookingMessage(
        "reminder",
        shopSettings.value?.reminder_message,
        appointment,
        shop.name,
      );
}

function appointmentWhatsapp(appointment: AdminAppointment) {
  const message = appointmentMessage(appointment);
  return message && whatsapp.url(appointment.customer_phone, message);
}

async function logout() {
  await auth.logout();
  await router.push("/login");
}

watch(adminSection, (section) => {
  if (section === "exceptions") void loadConflicts();
});

watch(
  () => whatsapp.errorMessage,
  (message) => {
    if (message) errorMessage.value = message;
  },
);

onMounted(async () => {
  void whatsapp.load();
  await Promise.all([loadAdminData(), loadCustomers(), loadAppointments()]);
});
</script>

<template>
  <main class="admin-content">
    <v-container class="admin-container">
      <header class="admin-intro">
        <div>
          <p class="section-kicker">Painel administrativo</p>
          <h1>
            {{
              [...primaryNavItems, ...moreNavItems].find(
                (item) => item.key === adminSection,
              )?.label ?? ""
            }}
          </h1>
        </div>
        <v-btn class="logout-button" variant="text" @click="logout">Sair</v-btn>
      </header>

      <nav class="admin-navigation" aria-label="Navegação administrativa">
        <div class="admin-brand">
          <UserAvatar
            v-if="shop.avatarId"
            class="admin-brand-photo"
            :name="shop.name"
            :avatar-id="shop.avatarId"
          />
          <strong>{{ shop.name }}</strong>
          <span>Sistema de Gestão</span>
        </div>
        <button
          v-for="item in primaryNavItems"
          :key="item.key"
          class="admin-nav-item"
          :class="{ 'admin-nav-item--active': adminSection === item.key }"
          :aria-current="adminSection === item.key ? 'page' : undefined"
          type="button"
          @click="selectAdminSection(item.key)"
        >
          <v-icon :icon="item.icon" size="19" />
          <span>{{ item.label }}</span>
        </button>
        <button
          class="admin-nav-more"
          :class="{
            'admin-nav-item--active': moreNavItems.some(
              (item) => item.key === adminSection,
            ),
          }"
          type="button"
          :aria-expanded="moreMenuOpen"
          @click="moreMenuOpen = true"
        >
          <v-icon icon="mdi-dots-horizontal" size="19" />
          <span>Mais</span>
        </button>
        <button
          v-for="item in moreNavItems"
          :key="`desktop-${item.key}`"
          class="admin-nav-item admin-nav-item--desktop-only"
          :class="{ 'admin-nav-item--active': adminSection === item.key }"
          :aria-current="adminSection === item.key ? 'page' : undefined"
          type="button"
          @click="selectAdminSection(item.key)"
        >
          <v-icon :icon="item.icon" size="19" />
          <span>{{ item.label }}</span>
        </button>
        <button class="admin-logout-nav" type="button" @click="logout">
          <v-icon icon="mdi-logout-variant" size="19" />
          <span>Sair</span>
        </button>
      </nav>

      <AppToast
        :error="errorMessage"
        :success="successMessage"
        @dismiss="
          errorMessage = '';
          successMessage = '';
        "
      />
      <v-progress-linear
        v-if="loading"
        indeterminate
        color="steel-blue"
        class="loading-line"
        aria-label="Carregando painel"
      />

      <v-row v-else class="admin-grid">
        <v-col v-if="adminSection === 'dashboard'" cols="12">
          <AdminDashboard
            @error="errorMessage = $event"
            @open-agenda="adminSection = 'appointments'"
            @open-customer="showAppointmentCustomer"
          />
        </v-col>

        <v-col
          v-if="adminSection === 'appointments'"
          cols="12"
          lg="8"
          class="calendar-column"
        >
          <section v-if="!appointmentsListView" class="panel calendar-shell">
            <div class="calendar-toolbar">
              <div>
                <p class="section-kicker">Operação</p>
                <h2>Semana de atendimentos</h2>
                <span>Gerencie os horários da barbearia</span>
              </div>
              <div class="calendar-actions">
                <div class="view-toggle" role="group" aria-label="Visualização">
                  <v-btn
                    :class="{ 'view-toggle-active': !appointmentsListView }"
                    :aria-pressed="!appointmentsListView"
                    prepend-icon="mdi-calendar-month-outline"
                    @click="setAppointmentsView(false)"
                    >Calendário</v-btn
                  ><v-btn
                    :class="{ 'view-toggle-active': appointmentsListView }"
                    :aria-pressed="appointmentsListView"
                    prepend-icon="mdi-format-list-bulleted"
                    @click="setAppointmentsView(true)"
                    >Lista</v-btn
                  >
                </div>
                <v-btn
                  class="secondary-button"
                  @click="shiftCalendar(-7)"
                  aria-label="Semana anterior"
                  ><v-icon icon="mdi-chevron-left"
                /></v-btn>
                <strong>{{ calendarRangeLabel }}</strong>
                <v-btn
                  class="secondary-button"
                  @click="shiftCalendar(7)"
                  aria-label="Próxima semana"
                  ><v-icon icon="mdi-chevron-right"
                /></v-btn>
                <v-btn
                  class="secondary-button clients-toggle-button"
                  prepend-icon="mdi-account-group-outline"
                  @click="clientsPanelOpen = true"
                  >Lista de clientes</v-btn
                >
              </div>
            </div>
            <div class="calendar-legend">
              <span><i class="legend-dot legend-dot--confirmed" />Agendado</span
              ><span><i class="legend-dot legend-dot--available" />Livre</span
              ><span
                ><i class="legend-dot legend-dot--pending" />Pré-agendado</span
              ><span class="calendar-tip"
                >Toque em um horário livre para agendar.</span
              >
            </div>
            <v-progress-linear
              v-if="loadingAppointments"
              indeterminate
              color="steel-blue"
            />
            <div
              v-if="singleDayCalendar"
              class="day-strip"
              role="group"
              aria-label="Dia da semana"
            >
              <button
                v-for="day in calendarDays"
                :key="`strip-${day.key}`"
                type="button"
                class="day-strip-item"
                :class="{
                  'day-strip-item--selected': day.key === calendarDate,
                  'day-strip-item--today': day.isToday,
                }"
                :aria-pressed="day.key === calendarDate"
                @click="calendarDate = day.key"
              >
                <span>{{ day.day }}</span><strong>{{ day.number }}</strong>
              </button>
            </div>
            <div
              class="calendar-board"
              :class="{ 'calendar-board--single': singleDayCalendar }"
            >
              <div v-if="!singleDayCalendar" class="calendar-corner">Hora</div>
              <template v-if="!singleDayCalendar"
                ><div
                  v-for="day in calendarDays"
                  :key="day.key"
                  class="calendar-day-header"
                  :class="{ 'calendar-day-header--today': day.isToday }"
                >
                  <span>{{ day.day }}</span><strong>{{ day.number }}</strong>
                </div></template
              >
              <template v-for="time in calendarTimes" :key="time">
                <div class="calendar-time">{{ time }}</div>
                <div
                  v-for="day in boardDays"
                  :key="`${day.key}-${time}`"
                  class="calendar-cell"
                  :class="{
                    'calendar-cell--occupied': isCalendarSlotOccupied(
                      day.key,
                      time,
                    ),
                    'calendar-cell--past': isPastSlot(day.key, time),
                  }"
                  @dragover="overCalendarCell"
                  @drop="dropCalendarCell($event, day.key, time)"
                >
                  <div
                    v-for="appointment in appointmentsAt(day.key, time)"
                    :key="appointment.id"
                    class="calendar-appointment-wrap"
                    :class="{
                      'calendar-appointment-wrap--dragging':
                        draggedAppointmentId === appointment.id,
                      'calendar-appointment-wrap--target':
                        dragOverAppointmentId === appointment.id,
                    }"
                  >
                    <button
                      class="calendar-appointment"
                      :class="`calendar-appointment--${appointment.status.toLowerCase()}`"
                      type="button"
                      :draggable="
                        ['PENDING', 'CONFIRMED'].includes(appointment.status)
                      "
                      :aria-label="`${appointment.customer_name}, ${formatTime(appointment.start_time)}. Abrir detalhes.`"
                      @click="openAppointmentDetails(appointment)"
                      @dragstart="startAppointmentDrag($event, appointment)"
                      @dragover="overAppointmentDrag($event, appointment)"
                      @drop="dropAppointment($event, appointment)"
                      @dragend="endAppointmentDrag"
                      @keydown.up.prevent="
                        prepareAccessibleMove(appointment, -1)
                      "
                      @keydown.down.prevent="
                        prepareAccessibleMove(appointment, 1)
                      "
                    >
                      <strong>{{ appointment.customer_name }}</strong><span
                        >{{ formatTime(appointment.start_time) }}–{{
                          formatTime(appointment.end_time)
                        }}</span
                      ><small>{{ appointment.service_names[0] }}</small>
                    </button>
                  </div>
                  <button
                    v-if="
                      !isCalendarSlotOccupied(day.key, time) &&
                      !isPastSlot(day.key, time)
                    "
                    class="calendar-add"
                    type="button"
                    :aria-label="`Agendar em ${day.number} de ${day.month} às ${time}`"
                    @click="openNewAppointment(day.key, time)"
                  >
                    +
                  </button>
                </div>
              </template>
            </div>
          </section>
          <section v-else class="panel appointments-list-shell">
            <div class="calendar-toolbar list-toolbar">
              <div>
                <p class="section-kicker">Operação</p>
                <h2>Lista de atendimentos</h2>
                <span>Busque por data, serviço ou status</span>
              </div>
              <div class="calendar-actions">
                <div class="view-toggle" role="group" aria-label="Visualização">
                  <v-btn
                    :class="{ 'view-toggle-active': !appointmentsListView }"
                    :aria-pressed="!appointmentsListView"
                    prepend-icon="mdi-calendar-month-outline"
                    @click="setAppointmentsView(false)"
                    >Calendário</v-btn
                  ><v-btn
                    :class="{ 'view-toggle-active': appointmentsListView }"
                    :aria-pressed="appointmentsListView"
                    prepend-icon="mdi-format-list-bulleted"
                    @click="setAppointmentsView(true)"
                    >Lista</v-btn
                  >
                </div>
                <v-btn
                  class="new-appointment-button"
                  prepend-icon="mdi-plus"
                  @click="startNewAppointment"
                  >Novo horário</v-btn
                >
                <v-btn
                  class="secondary-button clients-toggle-button"
                  prepend-icon="mdi-account-group-outline"
                  @click="clientsPanelOpen = true"
                  >Lista de clientes</v-btn
                >
              </div>
            </div>
            <div class="list-filter-row">
              <v-text-field
                v-model="filterDate"
                label="Filtrar por data"
                type="date"
                variant="outlined"
                density="compact"
                hide-details
                @update:model-value="loadAppointments()"
              /><v-select
                v-model="appointmentServiceFilter"
                label="Serviço"
                :items="[
                  { title: 'Todos os serviços', value: '' },
                  ...activeServices().map((service) => ({
                    title: service.name,
                    value: service.name,
                  })),
                ]"
                variant="outlined"
                density="compact"
                hide-details
              /><v-select
                v-model="filterStatus"
                label="Status"
                :items="[
                  { title: 'Todos (sem cancelados)', value: '' },
                  { title: 'Confirmados', value: 'CONFIRMED' },
                  { title: 'Concluídos', value: 'COMPLETED' },
                  { title: 'Cancelados', value: 'CANCELLED' },
                  { title: 'Não compareceu', value: 'NO_SHOW' },
                ]"
                variant="outlined"
                density="compact"
                hide-details
                @update:model-value="loadAppointments()"
              /><v-btn
                class="panel-action"
                variant="outlined"
                @click="
                  filterDate = '';
                  filterStatus = '';
                  appointmentServiceFilter = '';
                  loadAppointments();
                "
                >Ver todos</v-btn
              >
            </div>
            <p v-if="visibleAppointments.some(isActive)" class="swipe-hint">
              Deslize um cartão para a esquerda para concluir ou para a direita
              para cancelar.
            </p>
            <v-progress-linear
              v-if="loadingAppointments"
              indeterminate
              color="steel-blue"
              aria-label="Carregando agendamentos"
            />
            <div
              v-if="!visibleAppointments.length && !loadingAppointments"
              class="empty-state"
            >
              Nenhum agendamento encontrado.
            </div>
            <div class="appointments-list">
              <div
                v-for="appointment in visibleAppointments"
                :key="`list-${appointment.id}`"
                class="swipe-row"
                :class="
                  swipeDirection(appointment) &&
                  `swipe-row--${swipeDirection(appointment)}`
                "
              >
                <span
                  v-if="swipeDirection(appointment)"
                  class="swipe-label"
                  aria-hidden="true"
                  ><v-icon
                    :icon="
                      swipeDirection(appointment) === 'cancel'
                        ? 'mdi-close-circle-outline'
                        : 'mdi-check-circle-outline'
                    "
                    size="20"
                  />{{
                    {
                      cancel: "Cancelar",
                      complete: "Concluir",
                      blocked: "Só no dia",
                    }[
                      swipeDirection(appointment) as
                        "cancel" | "complete" | "blocked"
                    ]
                  }}</span
                >
                <div
                  class="appointment-list-card"
                  :class="{
                    'appointment-list-card--swiping':
                      swipeAppointmentId === appointment.id,
                    'appointment-list-card--completed':
                      appointment.status === 'COMPLETED',
                  }"
                  :style="
                    swipeAppointmentId === appointment.id
                      ? { transform: `translateX(${swipeOffset}px)` }
                      : undefined
                  "
                  @pointerdown="beginAppointmentSwipe($event, appointment)"
                  @pointermove="moveAppointmentSwipe($event, appointment)"
                  @pointerup="finishAppointmentSwipe(appointment)"
                  @pointercancel="
                    swipeStartX = null;
                    swipeAppointmentId = null;
                    swipeOffset = 0;
                  "
                >
                  <UserAvatar
                    class="appointment-list-avatar"
                    :name="appointment.customer_name"
                    :avatar-id="appointment.customer_avatar_id"
                    :action="`Ver perfil de ${appointment.customer_name}`"
                    @click="showAppointmentCustomer(appointment)"
                  />
                  <div class="appointment-list-person">
                    <strong>{{ appointment.customer_name }}</strong><small>{{
                      formatMoney(appointment.total_price_cents)
                    }}</small>
                  </div>
                  <div
                    class="appointment-list-field appointment-list-field--service"
                  >
                    <span>Serviço</span
                    ><strong>{{ appointment.service_names.join(" · ") }}</strong
                    ><small>{{ appointment.total_duration_minutes }} min</small>
                  </div>
                  <div
                    class="appointment-list-field appointment-list-field--date"
                  >
                    <span>Data</span
                    ><strong>{{ formatDateLabel(appointment.date) }}</strong>
                  </div>
                  <div
                    class="appointment-list-field appointment-list-field--time"
                  >
                    <span>Horário</span
                    ><strong>{{ formatTime(appointment.start_time) }}</strong>
                  </div>
                  <span
                    class="appointment-status"
                    :class="`appointment-status--${appointment.status.toLowerCase()}`"
                    ><i aria-hidden="true" />{{
                      statusLabel(appointment.status)
                    }}</span
                  >
                  <div class="appointment-list-actions">
                    <button
                      v-if="
                        ['PENDING', 'CONFIRMED'].includes(appointment.status)
                      "
                      type="button"
                      aria-label="Editar agendamento"
                      @click.stop="openAppointmentDetails(appointment)"
                    >
                      <v-icon icon="mdi-pencil-outline" size="18" />
                    </button>
                    <v-menu
                      v-if="
                        ['PENDING', 'CONFIRMED'].includes(appointment.status)
                      "
                      location="bottom end"
                      ><template #activator="{ props }"
                        ><v-btn
                          v-bind="props"
                          icon="mdi-dots-vertical"
                          variant="text"
                          size="small"
                          aria-label="Mais ações" /></template
                      ><v-list
                        ><v-list-item
                          v-if="isActive(appointment)"
                          :disabled="!canComplete(appointment)"
                          :subtitle="
                            canComplete(appointment)
                              ? undefined
                              : 'Disponível no dia'
                          "
                          prepend-icon="mdi-check-circle-outline"
                          title="Serviço concluído"
                          @click="
                            completeAppointment(appointment)
                          " /><v-list-item
                          v-if="appointmentWhatsapp(appointment)"
                          prepend-icon="mdi-whatsapp"
                          title="Lembrar pelo WhatsApp"
                          :href="appointmentWhatsapp(appointment)"
                          target="_blank"
                          rel="noopener noreferrer" /><v-list-item
                          v-if="appointment.possible_no_show"
                          prepend-icon="mdi-account-off-outline"
                          title="Não compareceu"
                          @click="markNoShow(appointment)" /><v-list-item
                          prepend-icon="mdi-close-circle-outline"
                          title="Cancelar agendamento"
                          @click="
                            cancelAdminAppointment(appointment)
                          " /></v-list
                    ></v-menu>
                    <v-menu
                      v-if="appointment.status === 'CANCELLED'"
                      location="bottom end"
                    >
                      <template #activator="{ props }">
                        <v-btn
                          v-bind="props"
                          icon="mdi-dots-vertical"
                          variant="text"
                          size="small"
                          aria-label="Ações do agendamento cancelado"
                        />
                      </template>
                      <v-list density="compact">
                        <v-list-item
                          v-if="appointmentWhatsapp(appointment)"
                          prepend-icon="mdi-whatsapp"
                          title="Avisar pelo WhatsApp"
                          :href="appointmentWhatsapp(appointment)"
                          target="_blank"
                          rel="noopener noreferrer"
                        />
                        <v-list-item
                          prepend-icon="mdi-delete-outline"
                          title="Excluir da lista"
                          @click="deleteCancelledAppointment(appointment)"
                        />
                      </v-list>
                    </v-menu>
                  </div>
                </div>
              </div>
            </div>
            <v-btn
              v-if="hasMoreAppointments"
              class="load-more"
              block
              variant="outlined"
              color="slate"
              :loading="loadingAppointments"
              @click="loadAppointments(true)"
              >Carregar mais antigos</v-btn
            >
          </section>
        </v-col>

        <v-col v-if="adminSection === 'appointments'" cols="12" lg="4">
          <section ref="manualPanelRef" class="panel panel--form manual-panel">
            <header class="panel-heading">
              <span class="panel-icon"
                ><v-icon icon="mdi-calendar-plus-outline"
              /></span>
              <div>
                <h2>Agendar cliente</h2>
                <p>Escolha cliente, serviço e horário</p>
              </div>
            </header>
            <CustomerSelect
              v-model="manualCustomerId"
              :selected="manualCustomer"
            />
            <v-select
              v-model="manualServiceIds"
              label="Serviços"
              :items="activeServices()"
              :item-title="serviceOptionTitle"
              item-value="id"
              multiple
              chips
              variant="outlined"
              :rules="[requiredRule]"
              @update:model-value="changeManualServices"
            />
            <v-text-field
              v-model="manualDuration"
              label="Duração (min)"
              type="number"
              inputmode="numeric"
              min="1"
              max="1440"
              prepend-inner-icon="mdi-timer-outline"
              variant="outlined"
              :disabled="!manualServiceIds.length"
              hide-details
              :aria-describedby="'manualDuration-hint'"
              @update:model-value="scheduleManualSlots"
            />
            <p :id="'manualDuration-hint'" class="duration-hint">
              {{ durationHint(manualServiceIds, manualDuration) }}
            </p>
            <v-text-field
              v-model="manualDate"
              label="Data"
              type="date"
              :min="formatDate(new Date())"
              variant="outlined"
              @update:model-value="loadManualSlots"
            />
            <div class="manual-slots">
              <v-btn
                v-for="slot in manualSlotOptions"
                :key="slot"
                class="manual-slot"
                :class="{
                  'manual-slot--selected': manualSlot === slot,
                  'manual-slot--occupied': isManualSlotOccupied(slot),
                }"
                variant="outlined"
                size="small"
                @click="selectManualSlot(slot)"
                :aria-pressed="manualSlot === slot"
                :aria-label="
                  isManualSlotOccupied(slot)
                    ? `${formatTime(slot)}, ocupado`
                    : formatTime(slot)
                "
                >{{ formatTime(slot) }}</v-btn
              >
              <span v-if="!manualSlotOptions.length" class="empty-slots">{{
                manualServiceIds.length
                  ? "Não há horários livres nesta data. Escolha outro dia."
                  : "Selecione serviços e data."
              }}</span>
            </div>
            <v-textarea
              v-model="manualNotes"
              label="Observações"
              rows="2"
              variant="outlined"
            />
            <v-btn
              class="save-button"
              block
              :loading="creatingAppointment"
              :disabled="
                !manualCustomerId ||
                !manualServiceIds.length ||
                !validDuration(manualDuration) ||
                !manualSlot
              "
              @click="createManualAppointment"
              >Confirmar agendamento</v-btn
            >
          </section>
        </v-col>

        <template v-if="adminSection === 'services'">
          <v-col cols="12" lg="8">
            <section class="panel">
              <header class="panel-heading">
                <span class="panel-icon"
                  ><v-icon icon="mdi-content-cut"
                /></span>
                <div>
                  <h2>Catálogo de serviços</h2>
                  <p>
                    {{ activeServices().length }} disponíveis para agendamento
                  </p>
                </div>
                <v-btn
                  class="panel-action"
                  variant="outlined"
                  prepend-icon="mdi-plus"
                  @click="
                    resetForm();
                    scrollToPanel(() => servicePanelRef);
                  "
                  >Novo serviço</v-btn
                >
              </header>
              <p v-if="!services.length" class="panel-empty">
                Nenhum serviço cadastrado.
              </p>
              <div v-else class="panel-list">
                <article
                  v-for="service in services"
                  :key="service.id"
                  class="list-card"
                  :class="{ 'list-card--inactive': !service.is_active }"
                >
                  <span class="list-card-avatar" aria-hidden="true"
                    ><v-icon icon="mdi-content-cut" size="18"
                  /></span>
                  <div class="list-card-main">
                    <strong>{{ service.name }}</strong>
                    <span
                      >{{ service.duration_minutes }} min<template
                        v-if="service.description"
                      >
                        · {{ service.description }}</template
                      ></span
                    >
                  </div>
                  <div class="list-card-meta">
                    <strong>{{ formatMoney(service.price_cents) }}</strong>
                    <span
                      class="status-dot"
                      :class="{ 'status-dot--on': service.is_active }"
                      >{{ service.is_active ? "Ativo" : "Inativo" }}</span
                    >
                  </div>
                  <div class="list-card-actions">
                    <button
                      class="icon-action"
                      type="button"
                      :aria-label="`Editar ${service.name}`"
                      @click="editService(service)"
                    >
                      <v-icon icon="mdi-pencil-outline" size="18" />
                    </button>
                    <v-menu v-if="service.is_active" location="bottom end">
                      <template #activator="{ props }">
                        <button
                          v-bind="props"
                          class="icon-action"
                          type="button"
                          :aria-label="`Mais ações de ${service.name}`"
                        >
                          <v-icon icon="mdi-dots-vertical" size="18" />
                        </button>
                      </template>
                      <v-list>
                        <v-list-item
                          prepend-icon="mdi-cancel"
                          title="Desativar"
                          @click="deactivateService(service)"
                        />
                      </v-list>
                    </v-menu>
                  </div>
                </article>
              </div>
            </section>
          </v-col>
          <v-col cols="12" lg="4">
            <section
              ref="servicePanelRef"
              class="panel panel--form panel--sticky"
            >
              <header class="panel-heading">
                <span class="panel-icon"
                  ><v-icon icon="mdi-tag-plus-outline"
                /></span>
                <div>
                  <h2>
                    {{ editing() ? "Editar serviço" : "Cadastrar serviço" }}
                  </h2>
                  <p>Nome, preço e duração</p>
                </div>
              </header>
              <div class="panel-fields">
                <v-text-field
                  v-model="form.name"
                  label="Nome do serviço"
                  variant="outlined"
                  :rules="[requiredRule]"
                />
                <v-textarea
                  v-model="form.description"
                  label="Descrição"
                  rows="3"
                  variant="outlined"
                  hide-details="auto"
                />
                <div class="panel-fields-row">
                  <v-text-field
                    v-model="form.price"
                    label="Preço (R$)"
                    placeholder="35,00"
                    variant="outlined"
                    :rules="[positiveNumberRule]"
                  />
                  <v-text-field
                    v-model="form.duration"
                    label="Minutos"
                    type="number"
                    variant="outlined"
                    :rules="[positiveNumberRule]"
                  />
                </div>
                <v-btn
                  class="save-button"
                  block
                  :loading="saving"
                  @click="saveService"
                >
                  {{ editing() ? "Salvar alterações" : "Cadastrar serviço" }}
                </v-btn>
              </div>
            </section>
          </v-col>
        </template>

        <v-col v-if="adminSection === 'hours'" cols="12">
          <section class="panel">
            <header class="panel-heading">
              <span class="panel-icon"
                ><v-icon icon="mdi-clock-outline"
              /></span>
              <div>
                <h2>Horários de funcionamento</h2>
                <p>Pausa para o almoço e períodos de cada dia</p>
              </div>
            </header>
            <div
              class="lunch-card"
              role="group"
              aria-label="Pausa para o almoço"
            >
              <v-checkbox
                v-model="lunchForm.enabled"
                label="Fechar a agenda para o almoço"
                hide-details
              />
              <div v-if="lunchForm.enabled" class="lunch-times">
                <v-text-field
                  v-model="lunchForm.start"
                  label="Início do almoço"
                  type="time"
                  variant="outlined"
                  density="compact"
                  hide-details
                />
                <v-text-field
                  v-model="lunchForm.end"
                  label="Fim do almoço"
                  type="time"
                  variant="outlined"
                  density="compact"
                  hide-details
                />
              </div>
              <p class="section-note">
                Vale para todos os dias. Fora do almoço, a agenda abre conforme
                os períodos abaixo. Horários já marcados não mudam.
              </p>
              <v-btn
                class="save-button"
                :loading="savingLunch"
                @click="saveLunch"
                >Salvar almoço</v-btn
              >
            </div>
            <div class="days-grid">
              <div v-for="day in days" :key="day.weekday" class="day-row">
                <div class="day-heading">
                  <strong class="day-label">{{ day.label }}</strong>
                  <span v-if="!day.intervals.length">Fechado</span>
                </div>
                <div
                  v-for="(interval, index) in day.intervals"
                  :key="index"
                  class="day-period"
                  role="group"
                  :aria-label="`${day.label}, período ${index + 1}`"
                >
                  <v-text-field
                    v-model="interval.start"
                    label="Abre"
                    type="time"
                    variant="outlined"
                    density="compact"
                    hide-details
                  />
                  <v-text-field
                    v-model="interval.end"
                    label="Fecha"
                    type="time"
                    variant="outlined"
                    density="compact"
                    hide-details
                  />
                  <v-btn
                    icon="mdi-delete-outline"
                    variant="text"
                    size="small"
                    :aria-label="`Remover período ${index + 1} de ${day.label}`"
                    @click="day.intervals.splice(index, 1)"
                  />
                </div>
                <v-btn
                  class="day-add"
                  variant="text"
                  prepend-icon="mdi-plus"
                  :aria-label="`Adicionar período em ${day.label}`"
                  @click="addInterval(day)"
                  >Adicionar período</v-btn
                >
              </div>
            </div>
            <v-btn
              class="save-button"
              :loading="savingHours"
              @click="saveBusinessHours"
              >Salvar horários</v-btn
            >
          </section>
        </v-col>

        <template v-if="adminSection === 'customers'">
          <v-col cols="12" lg="8">
            <section class="panel">
              <header class="panel-heading">
                <span class="panel-icon"
                  ><v-icon icon="mdi-account-group-outline"
                /></span>
                <div>
                  <h2>Clientes da barbearia</h2>
                  <p>Encontre, edite ou agende um horário</p>
                </div>
                <v-btn
                  class="panel-action"
                  variant="outlined"
                  prepend-icon="mdi-plus"
                  @click="
                    resetCustomerForm();
                    scrollToPanel(() => customerPanelRef);
                  "
                  >Novo cliente</v-btn
                >
              </header>
              <v-text-field
                v-model="customerSearch"
                label="Buscar por nome, telefone ou usuário"
                prepend-inner-icon="mdi-magnify"
                variant="outlined"
                density="compact"
                hide-details
                class="customer-search"
                :loading="loadingCustomers"
              />
              <p
                v-if="!customers.length && !loadingCustomers"
                class="panel-empty"
              >
                Nenhum cliente encontrado.
              </p>
              <div v-else class="panel-list">
                <article
                  v-for="customer in customers"
                  :key="customer.id"
                  class="list-card"
                  :class="{ 'list-card--inactive': !customer.is_active }"
                >
                  <UserAvatar
                    class="list-card-avatar"
                    :name="customer.full_name"
                    :avatar-id="customer.avatar_id"
                    :action="`Ver perfil de ${customer.full_name}`"
                    @click="personPreview = customer"
                  />
                  <div class="list-card-main">
                    <strong>{{ customer.full_name }}</strong>
                    <span v-if="customer.username || customer.email">{{
                      [
                        customer.username && `@${customer.username}`,
                        customer.email,
                      ]
                        .filter(Boolean)
                        .join(" · ")
                    }}</span>
                    <WhatsAppLink
                      v-if="customer.phone"
                      :phone="customer.phone"
                      :name="customer.full_name"
                    />
                    <span v-else>Sem telefone cadastrado</span>
                  </div>
                  <div class="list-card-meta">
                    <span
                      class="status-dot"
                      :class="{ 'status-dot--on': customer.is_active }"
                      >{{ customer.is_active ? "Ativo" : "Inativo" }}</span
                    >
                  </div>
                  <div class="list-card-actions">
                    <button
                      v-if="customer.is_active"
                      class="icon-action"
                      type="button"
                      :aria-label="`Agendar para ${customer.full_name}`"
                      @click="openCustomerBooking(customer)"
                    >
                      <v-icon icon="mdi-calendar-plus-outline" size="18" />
                    </button>
                    <button
                      class="icon-action"
                      type="button"
                      :aria-label="`Editar ${customer.full_name}`"
                      @click="editCustomer(customer)"
                    >
                      <v-icon icon="mdi-pencil-outline" size="18" />
                    </button>
                    <v-menu v-if="customer.is_active" location="bottom end">
                      <template #activator="{ props }">
                        <button
                          v-bind="props"
                          class="icon-action"
                          type="button"
                          :aria-label="`Mais ações de ${customer.full_name}`"
                        >
                          <v-icon icon="mdi-dots-vertical" size="18" />
                        </button>
                      </template>
                      <v-list>
                        <v-list-item
                          prepend-icon="mdi-key-outline"
                          title="Gerar nova senha"
                          @click="generatePassword(customer.id)"
                        />
                        <v-list-item
                          prepend-icon="mdi-cancel"
                          title="Desativar"
                          @click="deactivateCustomer(customer)"
                        />
                      </v-list>
                    </v-menu>
                  </div>
                </article>
              </div>
              <v-btn
                v-if="hasMoreCustomers"
                class="panel-action load-more"
                block
                variant="outlined"
                :loading="loadingCustomers"
                @click="loadCustomers(true)"
                >Carregar mais</v-btn
              >
            </section>
          </v-col>
          <v-col cols="12" lg="4">
            <section
              ref="customerPanelRef"
              class="panel panel--form panel--sticky"
            >
              <header class="panel-heading">
                <span class="panel-icon"
                  ><v-icon icon="mdi-account-plus-outline"
                /></span>
                <div>
                  <h2>
                    {{
                      customerForm.id ? "Editar cliente" : "Cadastrar cliente"
                    }}
                  </h2>
                  <p>Dados de contato e acesso</p>
                </div>
              </header>
              <div :key="customerFormKey" class="panel-fields">
                <PhotoPicker
                  v-model="customerPhoto"
                  :name="customerForm.full_name"
                  :avatar-id="customerAvatarId"
                  label="foto do cliente"
                  @failed="errorMessage = $event"
                />
                <v-text-field
                  v-model="customerForm.full_name"
                  label="Nome completo"
                  variant="outlined"
                  :rules="[requiredRule]"
                />
                <v-text-field
                  v-model="customerForm.phone"
                  label="Telefone com DDD"
                  placeholder="(85) 99999-0000"
                  type="tel"
                  maxlength="30"
                  variant="outlined"
                  :rules="[requiredRule]"
                  @blur="customerForm.phone = formatPhone(customerForm.phone)"
                />
                <v-text-field
                  v-model="customerForm.username"
                  label="Nome de usuário (opcional)"
                  autocomplete="off"
                  autocapitalize="none"
                  spellcheck="false"
                  maxlength="30"
                  variant="outlined"
                />
                <v-text-field
                  v-model="customerForm.email"
                  label="E-mail (opcional)"
                  type="email"
                  variant="outlined"
                />
                <p v-if="!customerForm.id" class="panel-hint">
                  Ao cadastrar, o sistema gera uma senha provisória para você
                  enviar pelo WhatsApp.
                </p>
                <v-btn
                  v-else
                  class="secondary-button"
                  block
                  prepend-icon="mdi-key-outline"
                  :loading="generatingPassword"
                  @click="generatePassword(customerForm.id)"
                  >Gerar nova senha</v-btn
                >
                <v-btn
                  class="save-button"
                  block
                  :loading="savingCustomer"
                  @click="saveCustomer"
                  >{{
                    customerForm.id ? "Salvar alterações" : "Cadastrar cliente"
                  }}</v-btn
                >
              </div>
            </section>
          </v-col>
        </template>

        <template v-if="adminSection === 'settings'">
          <v-col cols="12" md="6">
            <section class="panel panel--form panel--fill">
              <header class="panel-heading">
                <span class="panel-icon"
                  ><v-icon icon="mdi-account-cog-outline"
                /></span>
                <div>
                  <h2>Seus dados</h2>
                  <p>Perfil e acesso do administrador</p>
                </div>
              </header>
              <div class="panel-fields">
                <ProfileForm
                  variant="outlined"
                  @saved="successMessage = $event"
                  @photo-saved="successMessage = $event"
                  @failed="errorMessage = $event"
                />
              </div>
            </section>
          </v-col>
          <v-col cols="12" md="6">
            <section class="panel panel--form panel--fill">
              <header class="panel-heading">
                <span class="panel-icon"
                  ><v-icon icon="mdi-storefront-outline"
                /></span>
                <div>
                  <h2>Dados da barbearia</h2>
                  <p>Nome, fuso e regras de agendamento</p>
                </div>
              </header>
              <div class="panel-fields">
                <PhotoPicker
                  :name="shop.name"
                  :avatar-id="shop.avatarId"
                  label="foto da barbearia"
                  :loading="savingShopPhoto"
                  @update:model-value="saveShopPhoto"
                  @failed="errorMessage = $event"
                />
                <p class="panel-hint">
                  A foto ou logomarca aparece para os clientes na agenda e no
                  login. É salva assim que você escolhe.
                </p>
                <v-text-field
                  v-model="settingsForm.name"
                  label="Nome da barbearia"
                  variant="outlined"
                />
                <v-select
                  v-model="settingsForm.timezone"
                  :items="timezoneOptions"
                  label="Fuso horário"
                  variant="outlined"
                />
                <div class="panel-fields-row panel-fields-row--wide">
                  <v-text-field
                    v-model="settingsForm.no_show_grace_minutes"
                    label="Tolerância de atraso (min)"
                    type="number"
                    variant="outlined"
                  />
                  <v-text-field
                    v-model="settingsForm.booking_days"
                    label="Dias para agendar"
                    hint="De 1 a 31, contando hoje"
                    persistent-hint
                    type="number"
                    min="1"
                    max="31"
                    variant="outlined"
                  />
                </div>
                <div class="panel-fields-row panel-fields-row--wide">
                  <v-text-field
                    v-model="settingsForm.min_cancellation_notice_minutes"
                    label="Aviso para cancelar (min)"
                    type="number"
                    variant="outlined"
                  />
                  <v-text-field
                    v-model="settingsForm.slot_granularity_minutes"
                    label="Intervalo (min)"
                    type="number"
                    variant="outlined"
                  />
                </div>
                <v-btn
                  class="save-button"
                  :loading="savingSettings"
                  @click="saveShopSettings"
                  >Salvar dados da barbearia</v-btn
                >
              </div>
            </section>
          </v-col>
        </template>

        <v-col v-if="adminSection === 'settings'" cols="12">
          <MessageSettings
            :texts="shopSettings"
            :shop="shop.name"
            @saved="messagesSaved"
            @failed="errorMessage = $event"
          />
        </v-col>

        <template v-if="adminSection === 'exceptions'">
          <v-col cols="12" lg="8">
            <section class="panel">
              <header class="panel-heading">
                <span class="panel-icon"
                  ><v-icon icon="mdi-calendar-alert-outline"
                /></span>
                <div>
                  <h2>Exceções da agenda</h2>
                  <p>Datas e horários fora da rotina</p>
                </div>
              </header>
              <div v-if="scheduleConflicts.length" class="conflicts-alert">
                <v-icon icon="mdi-account-alert-outline" aria-hidden="true" />
                <span>{{
                  scheduleConflicts.length === 1
                    ? "1 cliente continua marcado em um horário fechado."
                    : `${scheduleConflicts.length} clientes continuam marcados em horários fechados.`
                }}</span>
                <v-btn class="secondary-button" @click="conflictsOpen = true"
                  >Ver clientes</v-btn
                >
              </div>
              <h3 class="panel-subtitle">Feriados e dias especiais</h3>
              <p v-if="!specialDates.length" class="panel-empty">
                Nenhuma data especial cadastrada.
              </p>
              <div v-else class="panel-list">
                <article
                  v-for="item in specialPeriods"
                  :key="item.id"
                  class="list-card"
                >
                  <span class="list-card-avatar" aria-hidden="true"
                    ><v-icon icon="mdi-calendar-star" size="18"
                  /></span>
                  <div class="list-card-main">
                    <strong>{{ periodLabel(item) }}</strong>
                    <span>{{
                      [
                        item.label,
                        item.is_closed
                          ? "Fechado"
                          : `${item.custom_open_time?.slice(0, 5)} às ${item.custom_close_time?.slice(0, 5)}`,
                      ]
                        .filter(Boolean)
                        .join(" · ")
                    }}</span>
                  </div>
                  <div class="list-card-actions">
                    <button
                      class="icon-action"
                      type="button"
                      :aria-label="`Remover data especial de ${periodLabel(item)}`"
                      @click="removeSpecialDate(item)"
                    >
                      <v-icon icon="mdi-delete-outline" size="18" />
                    </button>
                  </div>
                </article>
              </div>
              <h3 class="panel-subtitle">Horários bloqueados</h3>
              <p v-if="!blockedSlots.length" class="panel-empty">
                Nenhum horário bloqueado.
              </p>
              <div v-else class="panel-list">
                <article
                  v-for="item in blockedSlots"
                  :key="item.id"
                  class="list-card"
                >
                  <span class="list-card-avatar" aria-hidden="true"
                    ><v-icon icon="mdi-lock-outline" size="18"
                  /></span>
                  <div class="list-card-main">
                    <strong
                      >{{ formatDateLabel(item.date) }} ·
                      {{ formatTime(item.start_time) }}–{{
                        formatTime(item.end_time)
                      }}</strong
                    >
                    <span>{{ item.reason || "Indisponibilidade manual" }}</span>
                  </div>
                  <div class="list-card-actions">
                    <button
                      class="icon-action"
                      type="button"
                      :aria-label="`Remover bloqueio de ${formatDateLabel(item.date)}`"
                      @click="removeBlockedSlot(item)"
                    >
                      <v-icon icon="mdi-delete-outline" size="18" />
                    </button>
                  </div>
                </article>
              </div>
            </section>
          </v-col>
          <v-col cols="12" lg="4">
            <section class="panel panel--form panel--sticky">
              <header class="panel-heading">
                <span class="panel-icon"
                  ><v-icon icon="mdi-calendar-plus-outline"
                /></span>
                <div>
                  <h2>Nova exceção</h2>
                  <p>Feche um dia, um período ou só um horário</p>
                </div>
              </header>
              <div
                class="segmented exception-mode"
                role="group"
                aria-label="Tipo de exceção"
              >
                <button
                  type="button"
                  :aria-pressed="exceptionMode === 'day'"
                  @click="exceptionMode = 'day'"
                >
                  Dia especial
                </button>
                <button
                  type="button"
                  :aria-pressed="exceptionMode === 'slot'"
                  @click="exceptionMode = 'slot'"
                >
                  Bloquear horário
                </button>
              </div>
              <div v-if="exceptionMode === 'day'" class="panel-fields">
                <div class="panel-fields-row">
                  <v-text-field
                    v-model="specialDateForm.date"
                    label="Do dia"
                    type="date"
                    variant="outlined"
                  />
                  <v-text-field
                    v-model="specialDateForm.end_date"
                    label="Até (opcional)"
                    type="date"
                    :min="specialDateForm.date"
                    variant="outlined"
                  />
                </div>
                <p class="panel-hint">
                  Para um dia só, deixe o segundo campo vazio. A descrição
                  aparece só para você.
                </p>
                <v-text-field
                  v-model="specialDateForm.label"
                  label="Descrição"
                  placeholder="Feriado, recesso ou evento"
                  variant="outlined"
                />
                <v-checkbox
                  v-model="specialDateForm.is_closed"
                  label="Barbearia fechada"
                  color="steel-blue"
                  hide-details
                />
                <div class="panel-fields-row" v-if="!specialDateForm.is_closed">
                  <v-text-field
                    v-model="specialDateForm.custom_open_time"
                    label="Abertura"
                    type="time"
                    variant="outlined"
                  />
                  <v-text-field
                    v-model="specialDateForm.custom_close_time"
                    label="Fechamento"
                    type="time"
                    variant="outlined"
                  />
                </div>
                <v-btn
                  class="save-button"
                  :loading="savingException"
                  @click="createSpecialDate"
                  >Adicionar exceção</v-btn
                >
              </div>
              <div v-else class="panel-fields">
                <v-text-field
                  v-model="blockedSlotForm.date"
                  label="Data"
                  type="date"
                  variant="outlined"
                />
                <div class="panel-fields-row">
                  <v-text-field
                    v-model="blockedSlotForm.start_time"
                    label="Início"
                    type="time"
                    variant="outlined"
                  />
                  <v-text-field
                    v-model="blockedSlotForm.end_time"
                    label="Fim"
                    type="time"
                    variant="outlined"
                  />
                </div>
                <v-text-field
                  v-model="blockedSlotForm.reason"
                  label="Motivo (opcional)"
                  variant="outlined"
                />
                <v-btn
                  class="save-button"
                  :loading="savingException"
                  @click="createBlockedSlot"
                  >Bloquear horário</v-btn
                >
              </div>
            </section>
          </v-col>
        </template>
      </v-row>

      <ScheduleConflictsDialog
        :open="conflictsOpen"
        :appointments="scheduleConflicts"
        :cancellation-message="conflictMessage"
        @close="conflictsOpen = false"
        @changed="conflictsChanged"
      />
      <v-dialog
        :model-value="Boolean(pendingAction)"
        max-width="440"
        @update:model-value="(value) => !value && (pendingAction = null)"
      >
        <v-card class="confirmation-dialog">
          <v-card-title class="dialog-title-row"
            ><span>{{ pendingActionText.title }}</span
            ><v-btn
              icon="mdi-close"
              variant="text"
              aria-label="Fechar"
              @click="pendingAction = null"
          /></v-card-title>
          <v-card-text>
            {{ pendingActionText.message }}
          </v-card-text>
          <v-card-actions>
            <v-btn
              class="secondary-button"
              :disabled="processingAction"
              @click="pendingAction = null"
              >Não, voltar</v-btn
            >
            <v-btn
              :class="
                pendingAction?.type === 'cancel'
                  ? 'danger-button'
                  : pendingAction?.type === 'complete'
                    ? 'modal-confirm-button success-button'
                    : 'modal-confirm-button'
              "
              :loading="processingAction"
              @click="confirmPendingAction"
              >Sim, confirmar</v-btn
            >
          </v-card-actions>
        </v-card>
      </v-dialog>
      <v-dialog
        v-model="replacementDialogOpen"
        max-width="460"
        width="calc(100% - 32px)"
      >
        <v-card class="replacement-dialog">
          <v-card-title>Substituir agendamento?</v-card-title>
          <v-card-text>
            <p>
              O horário {{ formatTime(replacementSlot) }} já está ocupado. Ao
              confirmar o novo agendamento, o abaixo será cancelado e o cliente
              receberá um aviso por e-mail, se tiver um cadastrado:
            </p>
            <ul>
              <li
                v-for="appointment in replacementAppointments"
                :key="appointment.id"
              >
                {{ appointment.customer_name }} —
                {{ formatTime(appointment.start_time) }}–{{
                  formatTime(appointment.end_time)
                }}
              </li>
            </ul>
          </v-card-text>
          <v-card-actions>
            <v-btn class="secondary-button" @click="cancelReplacement"
              >Não, voltar</v-btn
            >
            <v-btn class="modal-confirm-button" @click="confirmReplacement"
              >Sim, substituir</v-btn
            >
          </v-card-actions>
        </v-card>
      </v-dialog>
      <v-dialog
        :model-value="Boolean(reorderPreview)"
        max-width="560"
        @update:model-value="(value) => !value && (reorderPreview = null)"
      >
        <v-card class="confirmation-dialog reorder-dialog">
          <v-card-title class="dialog-title-row"
            ><span>Confirmar alteração da ordem?</span
            ><v-btn
              icon="mdi-close"
              variant="text"
              aria-label="Fechar"
              @click="reorderPreview = null"
          /></v-card-title>
          <v-card-text v-if="reorderPreview">
            <p>
              <strong>{{ reorderPreview.moved.customer_name }}</strong> será
              movido de
              <strong>{{ reorderPreview.fromTime.slice(0, 5) }}</strong> para
              <strong>{{ reorderPreview.toTime.slice(0, 5) }}</strong>.
            </p>
            <p v-if="reorderPreview.affected.length">
              Os seguintes clientes também terão seus horários ajustados:
            </p>
            <ul
              v-if="reorderPreview.affected.length"
              class="reorder-affected-list"
            >
              <li
                v-for="item in reorderPreview.affected"
                :key="item.appointment.id"
              >
                <strong>{{ item.appointment.customer_name }}</strong>:
                {{ item.fromTime.slice(0, 5) }} →
                {{ item.toTime.slice(0, 5) }}
              </li>
            </ul>
            <p>
              Os serviços, valores e demais dados serão preservados. A alteração
              será conferida antes de salvar, e quem mudar de horário recebe um
              e-mail.
            </p>
          </v-card-text>
          <v-card-actions
            ><v-btn
              class="secondary-button"
              :disabled="savingReorder"
              @click="reorderPreview = null"
              >Cancelar</v-btn
            ><v-btn
              class="save-button"
              :loading="savingReorder"
              @click="confirmReorder"
              >Confirmar alteração</v-btn
            ></v-card-actions
          >
        </v-card>
      </v-dialog>
      <v-dialog
        v-model="appointmentDialogOpen"
        scrollable
        max-width="680"
        width="calc(100% - 32px)"
        @click:outside="
          appointmentDialogOpen = false;
          appointmentDialogEditMode = false;
        "
      >
        <v-card
          v-if="appointmentDialog"
          class="appointment-details-dialog appointment-details-dialog--standard"
        >
          <v-card-title class="dialog-title-row"
            ><span>{{
              appointmentDialogEditMode
                ? "Editar agendamento"
                : "Detalhes do agendamento"
            }}</span
            ><v-btn
              icon="mdi-close"
              variant="text"
              aria-label="Fechar"
              @click="
                appointmentDialogOpen = false;
                appointmentDialogEditMode = false;
              "
          /></v-card-title>
          <v-card-text v-if="appointmentDialogEditMode" class="dialog-fields"
            ><p class="dialog-helper">Altere o que precisar e salve.</p>
            <CustomerSelect
              v-model="dialogCustomerId"
              variant="filled"
              hide-details
              :selected="{
                id: appointmentDialog.customer_id,
                full_name: appointmentDialog.customer_name,
              }" /><v-select
              v-model="dialogServiceIds"
              placeholder="Selecionar serviços..."
              prepend-inner-icon="mdi-content-cut"
              label="Serviços"
              :items="activeServices()"
              :item-title="serviceOptionTitle"
              item-value="id"
              multiple
              chips
              variant="filled"
              hide-details
              @update:model-value="changeDialogServices" />
            <v-text-field
              v-model="dialogDuration"
              label="Duração (min)"
              type="number"
              inputmode="numeric"
              min="1"
              max="1440"
              prepend-inner-icon="mdi-timer-outline"
              variant="filled"
              :disabled="!dialogServiceIds.length"
              hide-details
              :aria-describedby="'dialogDuration-hint'"
              @update:model-value="scheduleDialogSlots" />
            <p :id="'dialogDuration-hint'" class="duration-hint">
              {{ durationHint(dialogServiceIds, dialogDuration) }}
            </p>
            <div class="appointment-edit-grid">
              <v-text-field
                v-model="dialogDate"
                label="Data"
                type="date"
                variant="filled"
                hide-details
                @update:model-value="loadDialogSlots"
              /><v-select
                v-model="dialogSlot"
                label="Horário"
                :items="dialogSlots"
                no-data-text="Nenhum horário livre nesta data."
                variant="filled"
                hide-details
              />
            </div>
            <v-textarea
              v-model="dialogNotes"
              label="Observações"
              rows="3"
              variant="filled"
              hide-details
          /></v-card-text>
          <v-card-text v-else>
            <div class="appointment-detail-person">
              <UserAvatar
                class="detail-avatar"
                :name="appointmentDialog.customer_name"
                :avatar-id="appointmentDialog.customer_avatar_id"
                :action="`Ver perfil de ${appointmentDialog.customer_name}`"
                @click="showAppointmentCustomer(appointmentDialog)"
              />
              <div>
                <h3>{{ appointmentDialog.customer_name }}</h3>
                <WhatsAppLink
                  v-if="appointmentDialog.customer_phone"
                  :phone="appointmentDialog.customer_phone"
                  :name="appointmentDialog.customer_name"
                />
                <span v-else>Sem telefone cadastrado</span>
              </div>
            </div>
            <div class="appointment-detail-grid">
              <div>
                <small>Serviço</small
                ><strong>{{
                  appointmentDialog.service_names.join(" · ")
                }}</strong>
              </div>
              <div>
                <small>Preço</small
                ><strong>{{
                  formatMoney(appointmentDialog.total_price_cents)
                }}</strong>
              </div>
              <div>
                <small>Horário</small
                ><strong
                  >{{ formatDateLabel(appointmentDialog.date) }} ·
                  {{ formatTime(appointmentDialog.start_time) }}–{{
                    formatTime(appointmentDialog.end_time)
                  }}
                  ({{ appointmentDialog.total_duration_minutes }} min)</strong
                >
              </div>
              <div>
                <small>Status</small
                ><strong>{{ statusLabel(appointmentDialog.status) }}</strong>
              </div>
            </div>
            <p v-if="appointmentDialog.notes" class="detail-notes">
              <small>Observações</small>{{ appointmentDialog.notes }}
            </p>
            <v-btn
              v-if="appointmentWhatsapp(appointmentDialog)"
              class="secondary-button detail-whatsapp"
              block
              prepend-icon="mdi-whatsapp"
              :href="appointmentWhatsapp(appointmentDialog)"
              target="_blank"
              rel="noopener noreferrer"
              >{{
                appointmentDialog.status === "CANCELLED"
                  ? "Avisar cancelamento"
                  : "Enviar lembrete"
              }}</v-btn
            >
            <WhatsAppLink
              v-if="appointmentWhatsapp(appointmentDialog)"
              class="detail-whatsapp-retry"
              retry
              :phone="appointmentDialog.customer_phone"
              :name="appointmentDialog.customer_name"
              :message="appointmentMessage(appointmentDialog)"
            />
          </v-card-text>
          <v-card-actions
            v-if="appointmentDialogEditMode"
            class="detail-actions appointment-edit-actions"
            ><v-btn
              class="secondary-button"
              @click="cancelAppointmentDialogEdit"
              >Voltar</v-btn
            ><v-btn
              class="save-button"
              prepend-icon="mdi-content-save-outline"
              :loading="creatingAppointment"
              :disabled="
                !dialogCustomerId ||
                !dialogServiceIds.length ||
                !validDuration(dialogDuration) ||
                !dialogSlot
              "
              @click="submitAppointmentDialog"
              >Salvar edição</v-btn
            ></v-card-actions
          >
          <v-card-actions
            v-else-if="isActive(appointmentDialog)"
            class="detail-actions"
            ><v-btn
              class="complete-button"
              prepend-icon="mdi-check-circle-outline"
              :disabled="!canComplete(appointmentDialog)"
              :loading="processingAction"
              @click="
                completeAppointment(appointmentDialog);
                appointmentDialogOpen = false;
              "
              >Serviço concluído</v-btn
            >
            <p v-if="!canComplete(appointmentDialog)" class="action-note">
              {{ completeBlockedText(appointmentDialog) }}
            </p>
            <v-btn
              class="secondary-button"
              prepend-icon="mdi-pencil-outline"
              @click="editAppointmentFromDialog"
              >Editar</v-btn
            ><v-btn
              class="danger-outline-button"
              prepend-icon="mdi-calendar-remove-outline"
              @click="
                cancelAdminAppointment(appointmentDialog);
                appointmentDialogOpen = false;
              "
              >Cancelar horário</v-btn
            ></v-card-actions
          >
        </v-card>
        <v-card
          v-else
          class="appointment-booking-dialog appointment-booking-dialog--standard"
        >
          <v-card-title class="dialog-title-row"
            ><span>Agendar cliente</span
            ><v-btn
              icon="mdi-close"
              variant="text"
              aria-label="Fechar"
              @click="appointmentDialogOpen = false"
          /></v-card-title>
          <v-card-text class="dialog-fields"
            ><p class="dialog-helper">
              Selecione o cliente e os serviços para o horário escolhido.
            </p>
            <CustomerSelect
              v-model="dialogCustomerId"
              variant="filled"
              hide-details /><v-select
              v-model="dialogServiceIds"
              label="Serviços"
              :items="activeServices()"
              :item-title="serviceOptionTitle"
              item-value="id"
              multiple
              chips
              variant="filled"
              hide-details
              @update:model-value="changeDialogServices" />
            <v-text-field
              v-model="dialogDuration"
              label="Duração (min)"
              type="number"
              inputmode="numeric"
              min="1"
              max="1440"
              prepend-inner-icon="mdi-timer-outline"
              variant="filled"
              :disabled="!dialogServiceIds.length"
              hide-details
              :aria-describedby="'dialogDuration-hint'"
              @update:model-value="scheduleDialogSlots" />
            <p :id="'dialogDuration-hint'" class="duration-hint">
              {{ durationHint(dialogServiceIds, dialogDuration) }}
            </p>
            <v-select
              v-model="dialogSlot"
              :label="`Horário em ${formatDateLabel(dialogDate)}`"
              :items="dialogSlots"
              prepend-inner-icon="mdi-clock-outline"
              no-data-text="Nenhum horário livre"
              variant="filled"
              hide-details
              @update:model-value="dialogSlotNotice = ''" />
            <p v-if="dialogSlotNotice" class="dialog-notice" role="alert">
              {{ dialogSlotNotice }}
            </p>
            <v-textarea
              v-model="dialogNotes"
              label="Observações"
              rows="3"
              variant="filled"
              hide-details /></v-card-text
          ><v-card-actions
            ><v-btn
              class="secondary-button"
              @click="appointmentDialogOpen = false"
              >Cancelar</v-btn
            ><v-btn
              class="save-button"
              :loading="creatingAppointment"
              :disabled="
                !dialogCustomerId ||
                !dialogServiceIds.length ||
                !validDuration(dialogDuration) ||
                !dialogSlot
              "
              @click="submitAppointmentDialog"
              >Confirmar agendamento</v-btn
            ></v-card-actions
          >
        </v-card>
      </v-dialog>
      <v-dialog
        :model-value="Boolean(reschedulePreview)"
        max-width="460"
        @update:model-value="(value) => !value && (reschedulePreview = null)"
      >
        <v-card class="confirmation-dialog">
          <v-card-title class="dialog-title-row"
            ><span>Realocar agendamento?</span
            ><v-btn
              icon="mdi-close"
              variant="text"
              aria-label="Fechar"
              @click="reschedulePreview = null"
          /></v-card-title>
          <v-card-text v-if="reschedulePreview"
            >Deseja mover
            <strong>{{ reschedulePreview.appointment.customer_name }}</strong>
            de
            <strong>{{
              formatTime(reschedulePreview.appointment.start_time)
            }}</strong>
            para <strong>{{ reschedulePreview.time }}</strong>? O sistema
            validará disponibilidade, duração e conflitos antes de
            salvar.</v-card-text
          >
          <v-card-actions
            ><v-btn
              class="secondary-button"
              :disabled="savingReorder"
              @click="reschedulePreview = null"
              >Cancelar</v-btn
            ><v-btn
              class="save-button"
              :loading="savingReorder"
              @click="confirmReschedule"
              >Confirmar</v-btn
            ></v-card-actions
          >
        </v-card>
      </v-dialog>
      <v-dialog v-model="clientsPanelOpen" max-width="480" scrollable>
        <v-card class="clients-dialog">
          <v-card-title class="dialog-title-row"
            ><span>Lista de clientes</span
            ><v-btn
              icon="mdi-close"
              variant="text"
              aria-label="Fechar"
              @click="clientsPanelOpen = false"
          /></v-card-title>
          <v-card-text>
            <v-text-field
              v-model="customerSearch"
              label="Buscar por nome, telefone ou usuário"
              prepend-inner-icon="mdi-magnify"
              variant="outlined"
              density="compact"
              hide-details
              :loading="loadingCustomers"
            />
            <div
              v-for="customer in customers.filter((item) => item.is_active)"
              :key="customer.id"
              class="client-list-row"
            >
              <UserAvatar
                class="client-avatar"
                :name="customer.full_name"
                :avatar-id="customer.avatar_id"
                :action="`Ver perfil de ${customer.full_name}`"
                @click="personPreview = customer"
              />
              <div>
                <strong>{{ customer.full_name }}</strong>
                <WhatsAppLink
                  v-if="customer.phone"
                  :phone="customer.phone"
                  :name="customer.full_name"
                />
                <small v-else>Sem telefone cadastrado</small>
              </div>
              <v-btn
                class="secondary-button"
                @click="openCustomerBooking(customer)"
                >Agendar</v-btn
              >
            </div>
            <p
              v-if="!customers.length && !loadingCustomers"
              class="dialog-helper"
            >
              Nenhum cliente encontrado.
            </p>
            <v-btn
              v-if="hasMoreCustomers"
              block
              variant="text"
              :loading="loadingCustomers"
              @click="loadCustomers(true)"
              >Carregar mais</v-btn
            >
          </v-card-text>
        </v-card>
      </v-dialog>
      <v-bottom-sheet v-model="moreMenuOpen">
        <v-card class="more-sheet">
          <v-card-title>Mais opções</v-card-title>
          <v-list>
            <v-list-item
              v-for="item in moreNavItems"
              :key="item.key"
              :active="adminSection === item.key"
              :prepend-icon="item.icon"
              :title="item.label"
              @click="selectAdminSection(item.key)"
            />
            <v-list-item
              class="more-sheet-logout"
              prepend-icon="mdi-logout-variant"
              title="Sair"
              @click="logout"
            />
          </v-list>
        </v-card>
      </v-bottom-sheet>
      <PersonDialog :person="personPreview" @close="personPreview = null" />
      <TemporaryPasswordDialog
        :access="temporaryAccess"
        person="o cliente"
        :url="whatsapp.url(temporaryAccess?.phone, temporaryAccessMessage)"
        @close="temporaryAccess = null"
      >
        <WhatsAppLink
          v-if="temporaryAccess"
          class="temporary-password-retry"
          retry
          :phone="temporaryAccess.phone"
          :name="temporaryAccess.full_name"
          :message="temporaryAccessMessage"
        />
      </TemporaryPasswordDialog>
    </v-container>
  </main>
</template>

<style scoped>
.conflicts-alert {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 14px;
  padding: 12px 14px;
  border: 1px solid var(--text-danger);
  border-radius: 9px;
  color: var(--text-danger);
  font-size: 0.88rem;
}

.conflicts-alert > span {
  flex: 1 1 200px;
}

.admin-content {
  min-height: calc(100dvh - 64px);
  background: var(--paper);
  padding: 40px 20px 72px;
}
.admin-container {
  max-width: 1180px;
}
.admin-intro,
.admin-intro {
  align-items: flex-start;
  margin-bottom: 32px;
}
.admin-intro h1 {
  margin: 0;
  color: var(--ink);
  font-family: var(--font-ui);
  font-weight: 700;
}
.admin-intro h1 {
  font-size: clamp(2.3rem, 5vw, 3.5rem);
  line-height: 1;
}
.admin-intro p:not(.section-kicker) {
  margin: 12px 0 0;
  color: var(--slate);
}
.admin-navigation {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 10px;
  margin-bottom: 28px;
  padding: 8px;
  border: 1px solid var(--hairline);
  background: var(--surface-white-medium);
  backdrop-filter: blur(8px);
}
.admin-nav-item {
  display: flex;
  min-height: 52px;
  align-items: center;
  justify-content: center;
  gap: 9px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--navy);
  cursor: pointer;
  font-family: var(--font-ui);
  font-size: 0.84rem;
  font-weight: 600;
  transition:
    border-color var(--motion-fast),
    background-color var(--motion-fast),
    color var(--motion-fast),
    transform var(--motion-fast);
}
.admin-nav-item:active {
  transform: scale(0.98);
}
.admin-nav-item:hover,
.admin-nav-item--active {
  border-color: var(--surface-steel-blue-border);
  background: var(--surface-steel-blue-subtle);
  color: var(--navy);
}
.admin-nav-item--active {
  box-shadow: inset 0 -2px 0 var(--steel-blue);
}
.section-kicker {
  margin: 0 0 8px;
  color: var(--steel-blue);
  font-size: 0.72rem;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
.appointment-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--slate);
  font-size: 0.76rem;
  white-space: nowrap;
}
.appointment-status i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--slate);
}
.appointment-status--confirmed i {
  background: var(--color-confirmed);
}
.appointment-status--completed i {
  background: var(--color-completed);
}
.appointment-status--cancelled i {
  background: var(--color-cancelled);
}
.appointment-status--no_show i {
  background: var(--color-no-show);
}
.admin-nav-more {
  display: none;
  min-height: 52px;
  align-items: center;
  justify-content: center;
  gap: 9px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--color-paper);
  cursor: pointer;
  font-family: var(--font-ui);
  font-size: 0.84rem;
  font-weight: 600;
}
.admin-logout-nav {
  display: flex;
  min-height: 48px;
  align-items: center;
  gap: 9px;
  margin-top: auto;
  padding: 0 18px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--color-paper);
  cursor: pointer;
  font-family: var(--font-ui);
  font-size: 0.86rem;
  text-align: left;
}
.admin-logout-nav:hover {
  border-color: rgba(var(--color-steel-blue-rgb), 0.35);
  background: rgba(var(--color-steel-blue-rgb), 0.12);
  color: var(--color-paper);
}
.swipe-hint {
  margin-top: 8px;
  color: var(--slate);
  font-size: 0.72rem;
  font-weight: 400;
}
.manual-panel {
  height: 100%;
}
.manual-panel .section-kicker {
  color: var(--steel-blue);
}
.manual-panel :deep(.v-field--error:not(.v-field--disabled) .v-field__outline) {
  color: var(--surface-paper-outline-strong) !important;
}
.manual-panel :deep(.v-field--error .v-label),
.manual-panel :deep(.v-field--error .v-icon) {
  color: var(--color-slate) !important;
}
.manual-panel :deep(.v-messages__message) {
  display: none;
}
.manual-slot {
  border-color: var(--surface-paper-outline) !important;
  border-radius: var(--radius-control) !important;
  color: var(--paper) !important;
}
.manual-slot--selected {
  border-color: var(--steel-blue) !important;
  background: var(--color-action) !important;
  color: var(--on-action) !important;
}
.manual-slot--occupied {
  border-color: rgb(var(--danger-line-rgb)) !important;
  background: rgba(var(--danger-fill-rgb), 0.32) !important;
  color: var(--text-danger) !important;
  opacity: 1 !important;
}
.manual-slots .empty-slots {
  grid-column: 1 / -1;
  min-height: 48px;
  font-size: 0.78rem;
}
.loading-line {
  margin: 24px 0;
}
.customer-search {
  margin: 24px 0 8px;
}
.day-label {
  padding-top: 12px;
}
.logout-button {
  color: var(--steel-blue);
  text-transform: none;
}
.save-button {
  margin-top: 20px;
}
.swipe-row {
  position: relative;
  border-radius: 9px;
}
.swipe-row--complete {
  background: var(--color-success-action);
  color: var(--on-action);
}
.swipe-row--cancel {
  background: var(--color-danger-action);
  color: var(--on-action);
}
.swipe-row--blocked {
  background: var(--disabled-bg);
}
.swipe-label {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 16px;
  color: var(--on-action);
  font-size: 0.82rem;
  font-weight: 600;
}
.swipe-row--complete .swipe-label,
.swipe-row--blocked .swipe-label {
  justify-content: flex-end;
}
.appointment-list-card--swiping,
.appointment-list-card--swiping:hover {
  position: relative;
  background: var(--item-solid-hover);
  transition: none;
}
.empty-state {
  padding: 32px 0;
  color: var(--slate);
}

/* Painel premium: navegação lateral no desktop e superfície escura consistente. */
.admin-content {
  min-height: calc(100dvh - 64px);
  background: var(--page-bg);
  color: var(--color-paper);
}
.admin-container {
  max-width: 1440px;
}
.admin-intro h1 {
  color: var(--color-paper);
}
.admin-intro p:not(.section-kicker) {
  color: var(--color-slate);
}
.admin-navigation {
  background: var(--color-navy-deep);
  border-color: rgba(var(--color-slate-rgb), 0.22);
}
.admin-brand {
  display: none;
}
.admin-nav-item {
  color: var(--color-paper);
}
.admin-nav-item:hover,
.admin-nav-item--active {
  color: var(--color-paper);
  background: rgba(var(--color-steel-blue-rgb), 0.16);
}
.manual-panel :deep(input),
.manual-panel :deep(.v-label) {
  color: var(--color-paper);
}

@media (min-width: 961px) {
  .admin-container {
    padding-left: 248px;
  }
  .admin-navigation {
    position: fixed;
    z-index: 4;
    top: 64px;
    bottom: 0;
    left: 0;
    display: flex;
    width: 224px;
    flex-direction: column;
    gap: 6px;
    margin: 0;
    padding: 18px 12px;
    border-width: 0 1px 0 0;
    background: var(--color-navy-deep);
  }
  .admin-nav-item {
    justify-content: flex-start;
    min-height: 46px;
    padding: 0 14px;
    border-radius: var(--radius-sm);
  }
  .admin-nav-item--active {
    box-shadow: inset 3px 0 0 var(--color-steel-blue);
  }
}

@media (max-width: 600px) {
  .admin-intro {
    margin-bottom: 24px;
  }
  .admin-intro h1 {
    font-size: 2.25rem;
  }
}

.day-label {
  color: var(--color-paper);
  font-size: 0.9rem;
}
.day-period {
  padding: 0;
}
/* Calendário operacional inspirado na referência visual. */
.calendar-column {
  position: relative;
}
.calendar-shell,
.appointments-list-shell {
  position: relative;
  overflow: hidden;
}
.view-toggle {
  display: inline-flex;
  overflow: hidden;
  border: 1px solid rgba(var(--color-steel-blue-rgb), 0.62);
  border-radius: 9px;
  background: var(--control-bg);
}
.view-toggle .v-btn {
  min-height: 42px;
  border-radius: 0;
  color: var(--text-soft);
  text-transform: none;
}
.view-toggle .view-toggle-active {
  background: var(--color-action);
  color: var(--on-action);
}
.list-toolbar {
  margin-bottom: 20px;
}
.list-filter-row {
  margin-bottom: 18px;
}
.list-filter-row :deep(.v-field) {
  background: rgba(var(--color-ink-rgb), 0.34);
}
.appointments-list {
  display: grid;
  gap: 10px;
}
.appointment-list-card {
  padding: 12px 14px;
  border: 1px solid rgba(var(--color-slate-rgb), 0.24);
  border-radius: 9px;
  background: var(--item-bg);
  transition:
    transform var(--motion-fast),
    border-color var(--motion-fast),
    background var(--motion-fast);
}
.appointment-list-card:hover {
  border-color: rgba(var(--color-steel-blue-rgb), 0.72);
  background: var(--item-hover);
  transform: translateY(-1px);
}
.appointment-list-avatar {
  display: grid;
  width: 42px;
  height: 42px;
  place-items: center;
  border: 2px solid rgba(var(--color-steel-blue-rgb), 0.8);
  border-radius: 50%;
  background: var(--color-action);
  color: var(--on-action);
  font-weight: 700;
}
.appointment-list-person strong,
.appointment-list-person small,
.appointment-list-field span,
.appointment-list-field strong,
.appointment-list-field small {
  display: block;
}
.appointment-list-person strong,
.appointment-list-field strong {
  color: var(--color-paper);
  font-size: 0.82rem;
}
.appointment-list-person small,
.appointment-list-field span,
.appointment-list-field small {
  margin-top: 4px;
  color: var(--color-slate);
  font-size: 0.68rem;
}
.appointment-list-actions {
  display: flex;
  align-items: center;
  gap: 2px;
}
.appointment-list-actions > button {
  place-items: center;
  border: 1px solid rgba(var(--color-steel-blue-rgb), 0.42);
  border-radius: var(--radius-control);
  background: var(--icon-button-bg);
  color: var(--text-accent-strong);
  cursor: pointer;
}
.appointment-list-actions > button:hover {
  background: var(--color-action);
  color: var(--on-action);
}
.appointment-list-card .appointment-status {
  white-space: nowrap;
}
.calendar-toolbar {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 18px;
}
.calendar-toolbar h2 {
  margin: 0;
  color: var(--color-paper);
  font-size: clamp(1.45rem, 3vw, 2rem);
  font-weight: 700;
}
.calendar-toolbar span {
  color: var(--color-slate);
  font-size: 0.82rem;
}
.calendar-actions strong {
  color: var(--color-paper);
  text-align: center;
}
.calendar-actions .v-btn {
  text-transform: none;
  border-radius: 8px;
}
.calendar-legend {
  display: flex;
  gap: 20px;
  margin: 10px 0 16px 84px;
  color: var(--color-slate);
  font-size: 0.76rem;
}
.calendar-tip {
  margin-left: auto;
}
.calendar-legend span {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}
.legend-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  display: inline-block;
}
.legend-dot--confirmed {
  background: rgb(var(--danger-line-rgb));
}
.legend-dot--available {
  background: rgb(var(--ok-line-rgb));
}
.legend-dot--pending {
  background: rgb(var(--warn-line-rgb));
}
.calendar-board {
  border: 1px solid rgba(var(--color-slate-rgb), 0.22);
  border-radius: 10px;
}
.calendar-corner,
.calendar-day-header,
.calendar-time,
.calendar-cell {
  border-right: 1px solid rgba(var(--color-slate-rgb), 0.16);
  border-bottom: 1px solid rgba(var(--color-slate-rgb), 0.16);
}
.calendar-corner,
.calendar-day-header {
  min-height: 52px;
  padding: 10px;
  background: var(--calendar-head);
  color: var(--color-slate);
  font-size: 0.72rem;
}
.calendar-day-header {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  text-transform: uppercase;
}
.calendar-day-header strong {
  color: var(--color-paper);
  font-size: 1rem;
}
.calendar-day-header--today {
  background: rgba(var(--color-steel-blue-rgb), 0.2);
  box-shadow: inset 0 -2px var(--color-steel-blue);
}
.calendar-day-header--today span {
  color: var(--text-soft);
}
.calendar-time {
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding-top: 12px;
  color: var(--color-slate);
  font-size: 0.7rem;
  background: var(--calendar-time);
}
.calendar-cell {
  position: relative;
  min-height: 74px;
  padding: 4px;
  background: var(--calendar-cell);
}
.calendar-cell:hover {
  background: rgba(var(--color-steel-blue-rgb), 0.08);
}
.calendar-cell--occupied {
  background: rgba(var(--danger-fill-rgb), 0.2);
  box-shadow: inset 0 0 0 1px rgba(var(--danger-line-rgb), 0.32);
}
.calendar-cell--occupied:hover {
  background: rgba(var(--danger-fill-rgb), 0.28);
}
.calendar-cell--past:not(.calendar-cell--occupied) {
  background: var(--calendar-past);
}
.duration-hint {
  margin: 6px 2px 22px;
  color: var(--color-slate);
  font-size: 0.8rem;
  line-height: 1.35;
}
.calendar-add {
  width: 100%;
  height: 100%;
  min-height: 64px;
  border: 0;
  background: transparent;
  color: rgba(var(--color-steel-blue-rgb), 0.8);
  font-size: 1.2rem;
  opacity: 0;
  cursor: pointer;
}
.calendar-cell:hover .calendar-add {
  opacity: 1;
}
.calendar-appointment {
  display: flex;
  min-height: 62px;
  width: 100%;
  flex-direction: column;
  align-items: flex-start;
  padding: 7px;
  border: 1px solid transparent;
  border-radius: 7px;
  color: var(--color-paper);
  text-align: left;
  cursor: pointer;
}
.calendar-appointment strong {
  overflow: hidden;
  max-width: 100%;
  font-size: 0.72rem;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.calendar-appointment span,
.calendar-appointment small {
  color: rgba(var(--color-paper-rgb), 0.72);
  font-size: 0.62rem;
}
.calendar-appointment small {
  overflow: hidden;
  max-width: 100%;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.calendar-appointment--confirmed {
  border-color: rgba(var(--danger-line-rgb), 0.75);
  background: rgba(var(--danger-fill-rgb), 0.28);
}
.calendar-appointment--pending {
  border-color: rgba(var(--warn-line-rgb), 0.75);
  background: rgba(var(--warn-fill-rgb), 0.28);
}
.calendar-appointment--completed {
  border-color: rgba(var(--ok-line-rgb), 0.75);
  background: rgba(var(--ok-fill-rgb), 0.28);
}
.calendar-appointment--cancelled {
  opacity: 0.55;
  border-color: rgba(var(--color-slate-rgb), 0.55);
  background: rgba(var(--color-slate-rgb), 0.12);
}
.client-list {
  margin-top: 12px;
}
.client-list-row {
  display: grid;
  grid-template-columns: 34px minmax(0, 1fr) auto;
  align-items: center;
  gap: 10px;
  padding: 12px 0;
  border-bottom: 1px solid rgba(var(--color-slate-rgb), 0.15);
}
.client-list-row strong,
.client-list-row small {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.client-list-row strong {
  color: var(--color-paper);
  font-size: 0.82rem;
}
.client-list-row small {
  margin-top: 3px;
  color: var(--color-slate);
  font-size: 0.68rem;
}
.client-avatar {
  display: grid;
  width: 34px;
  height: 34px;
  place-items: center;
  border-radius: 50%;
  background: var(--color-action);
  color: var(--on-action);
  font-weight: 700;
}
.client-list-row .v-btn {
  min-height: 32px;
  padding-inline: 10px;
  color: var(--text-accent-strong);
  border-color: rgba(var(--color-steel-blue-rgb), 0.65);
  font-size: 0.7rem;
  text-transform: none;
}
.calendar-appointment-wrap {
  position: relative;
  height: 100%;
}
.calendar-appointment-wrap--dragging {
  opacity: 0.45;
  transform: scale(0.98);
}
.calendar-appointment-wrap--target {
  border-top: 3px solid var(--color-steel-blue);
  padding-top: 2px;
}
.calendar-appointment[draggable="true"] {
  cursor: grab;
}
.calendar-appointment[draggable="true"]:active {
  cursor: grabbing;
}
@media (min-width: 961px) {
  .admin-content {
    padding: 36px 32px 72px 256px;
    background: var(--page-bg);
  }
  .admin-container {
    width: 100%;
    max-width: none;
    margin: 0;
    padding: 0;
  }
  .admin-intro {
    margin-bottom: 28px;
  }
  .admin-intro .section-kicker,
  .admin-intro .logout-button {
    display: none;
  }
  .admin-intro h1 {
    font-family: var(--font-ui);
    font-size: 2rem;
    font-weight: 700;
  }
  .admin-navigation {
    width: 224px;
    background: var(--sidebar-bg);
    border-color: rgba(var(--color-steel-blue-rgb), 0.12);
  }
  .admin-nav-item--active,
  .admin-nav-item--active:hover {
    background: var(--color-action);
    color: var(--on-action);
    border-color: rgba(var(--color-steel-blue-rgb), 0.45);
    box-shadow: 0 8px 20px rgba(var(--color-steel-blue-rgb), 0.24);
  }
  .calendar-toolbar {
    align-items: center;
  }
  .calendar-toolbar h2 {
    font-size: 1.75rem;
  }
  .calendar-actions {
    max-width: 690px;
  }
  .calendar-board {
    min-width: 760px;
  }
}
@media (min-width: 961px) {
  .admin-content {
    min-height: calc(100dvh - 78px);
    padding: 36px 24px 72px 318px;
  }
  .admin-navigation {
    top: 0;
    width: 280px;
    padding: 24px 15px;
    background: var(--sidebar-bg);
  }
  .admin-brand {
    display: block;
    margin: 8px 18px 24px;
    order: -1;
    overflow-wrap: anywhere;
  }
  .admin-brand-photo {
    display: block;
    width: 64px;
    height: 64px;
    margin-bottom: 12px;
    border: 2px solid rgba(var(--color-steel-blue-rgb), 0.8);
    border-radius: 50%;
  }
  .admin-brand strong {
    display: block;
    color: var(--color-paper);
    font-size: 1.18rem;
    line-height: 1.25;
  }
  .admin-brand span {
    color: var(--text-muted);
    font-size: 0.68rem;
  }
  .admin-nav-item {
    min-height: 52px;
    padding: 0 18px;
    border-radius: 9px;
    font-size: 0.86rem;
  }
  .admin-nav-item--active {
    background: var(--color-action);
    color: var(--on-action);
  }
  .admin-intro {
    margin-bottom: 28px;
  }
  .admin-intro h1 {
    font-size: 2rem;
  }
  .calendar-column {
    min-width: 0;
  }
  .appointments-list-shell {
    min-height: 680px;
  }
  .appointment-list-card {
    min-height: 78px;
  }
}
.appointment-list-card {
  touch-action: pan-y;
  user-select: none;
}
.appointment-edit-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.appointment-list-card--completed {
  border-color: rgba(var(--ok-line-rgb), 0.68);
  background: rgba(var(--ok-fill-rgb), 0.3);
}
.appointment-list-card--completed:hover {
  border-color: rgba(var(--ok-line-rgb), 0.85);
  background: rgba(var(--ok-fill-rgb), 0.38);
}

/* Responsividade estrutural: os controles da agenda nunca devem depender da
   largura intrínseca dos textos para caber na viewport. */
.admin-content,
.admin-container,
.admin-grid,
.admin-grid > .v-col,
.calendar-column,
.calendar-shell,
.appointments-list-shell {
  min-width: 0;
}

.calendar-board {
  -webkit-overflow-scrolling: touch;
}

.calendar-toolbar > div:first-child {
  min-width: 0;
}

.calendar-toolbar h2,
.calendar-toolbar span,
.appointment-list-person,
.appointment-list-field {
  overflow-wrap: anywhere;
}

.view-toggle {
  min-width: 0;
}

@media (max-width: 960px) {
  .admin-container {
    width: 100%;
    max-width: none;
    padding-inline: 0;
  }
}

@media (max-width: 600px) {
  .admin-intro {
    gap: 12px;
  }

  .admin-intro h1 {
    max-width: 100%;
    overflow-wrap: anywhere;
  }
}

@media (min-width: 961px) {
  .admin-grid > .v-col {
    min-width: 0;
  }
}

/* ------------------------------------------------------------------
   Layout responsivo do painel. Uma regra por componente; os pontos de
   corte são 960px (menu lateral vira barra inferior) e 600px (celular).
   Listas usam container queries: respondem ao espaço que têm, não à tela.
   ------------------------------------------------------------------ */

.lunch-card {
  display: grid;
  gap: 12px;
  margin-bottom: 16px;
  padding: 16px;
  border: 1px solid rgba(var(--color-slate-rgb), 0.24);
  border-radius: 9px;
  background: var(--item-bg);
}

.lunch-card .section-note {
  margin: 0;
}

.lunch-times {
  display: grid;
  max-width: 420px;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 120px), 1fr));
  gap: 12px;
}

/* Nomes e e-mails longos quebram em vez de alargar a página. */

.section-note {
  margin: 12px 0 16px;
  color: var(--color-slate);
  font-size: 0.85rem;
}

/* Agenda: barra de ações */
.calendar-toolbar {
  flex-wrap: wrap;
}

.calendar-actions {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}

.calendar-actions strong {
  min-width: 120px;
  text-align: center;
}

/* Agenda: lista */
.list-filter-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 150px), 1fr));
  gap: 10px;
  margin-bottom: 18px;
}

.list-filter-row .v-btn {
  height: 44px;
}

.appointments-list {
  container-type: inline-size;
}

.appointment-list-card {
  display: grid;
  grid-template-areas:
    "avatar person actions"
    "service service service"
    "date time status";
  grid-template-columns: 42px minmax(0, 1fr) auto;
  align-items: center;
  gap: 10px 12px;
  padding: 12px;
}

.appointment-list-avatar {
  grid-area: avatar;
}

.appointment-list-person {
  min-width: 0;
  grid-area: person;
}

.appointment-list-field {
  min-width: 0;
}

.appointment-list-field--service {
  grid-area: service;
}

.appointment-list-field--date {
  grid-area: date;
}

.appointment-list-field--time {
  grid-area: time;
}

.appointment-list-card .appointment-status {
  grid-area: status;
  justify-self: end;
}

.appointment-list-actions {
  grid-area: actions;
  justify-self: end;
}

.appointment-list-actions > button {
  display: grid;
  width: 44px;
  height: 44px;
}

/* Data e hora precisam de mais que a coluna do avatar. */
@container (max-width: 559px) {
  .appointment-list-card {
    grid-template-areas:
      "avatar avatar person person actions"
      "service service service service service"
      "date date date time status";
    grid-template-columns: 21px 21px minmax(0, 1fr) minmax(56px, 1fr) auto;
  }
}

@container (min-width: 560px) and (max-width: 859px) {
  .appointment-list-card {
    grid-template-areas:
      "avatar person date time actions"
      "avatar service service status status";
    grid-template-columns: 42px minmax(0, 1.4fr) minmax(0, 1fr) 64px auto;
  }
}

@container (min-width: 860px) {
  .appointment-list-card {
    grid-template-areas: "avatar person service date time status actions";
    grid-template-columns:
      42px minmax(120px, 1.2fr) minmax(120px, 1.2fr) minmax(100px, auto)
      56px auto auto;
  }
}

.load-more {
  margin-top: 14px;
}

.swipe-hint {
  display: none;
}

@media (pointer: coarse) {
  .swipe-hint {
    display: block;
    margin: 0 0 12px;
    color: var(--color-slate);
    font-size: 0.78rem;
  }
}

/* Agenda: calendário */
.calendar-board {
  display: grid;
  grid-template-columns: 60px repeat(7, minmax(104px, 1fr));
  overflow: auto;
}

.calendar-board--single {
  min-width: 0 !important;
  grid-template-columns: 56px minmax(0, 1fr);
}

.calendar-board--single .calendar-cell {
  min-height: 56px;
}

.calendar-board--single .calendar-appointment strong {
  font-size: 0.95rem;
}

.calendar-board--single .calendar-appointment span,
.calendar-board--single .calendar-appointment small {
  font-size: 0.8rem;
}

.calendar-board--single .calendar-time {
  font-size: 0.8rem;
}

/* Sem mouse não existe hover: o botão de adicionar precisa aparecer. */
@media (hover: none) {
  .calendar-add {
    opacity: 0.8;
  }
}

.calendar-add:focus-visible {
  opacity: 1;
}

.panel-hint {
  margin: 0;
  color: var(--text-muted);
  font-size: 0.82rem;
}
.temporary-password-retry {
  justify-self: center;
}
.detail-whatsapp {
  margin-top: 14px;
}

.detail-whatsapp-retry {
  display: flex;
  margin: 4px auto 0;
}

.day-strip {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 4px;
  margin-bottom: 12px;
}

.day-strip-item {
  display: grid;
  min-height: 56px;
  place-content: center;
  border: 1px solid rgba(var(--color-slate-rgb), 0.24);
  border-radius: 8px;
  background: transparent;
  color: var(--color-paper);
  cursor: pointer;
  text-align: center;
}

.day-strip-item span {
  color: var(--text-muted);
  font-size: 0.7rem;
  text-transform: capitalize;
}

.day-strip-item--today {
  border-color: var(--color-steel-blue);
}

.day-strip-item--selected {
  background: var(--color-action);
  color: var(--on-action);
}

.day-strip-item--selected span {
  color: var(--on-action);
}

/* Horários de funcionamento */
.days-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 300px), 1fr));
  gap: 12px;
  margin-bottom: 20px;
}

.day-row {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 10px;
  padding: 14px;
  border: 1px solid rgba(var(--color-slate-rgb), 0.24);
  border-radius: 9px;
  background: var(--item-bg);
}

.day-heading {
  display: flex;
  min-height: 28px;
  align-items: center;
  justify-content: space-between;
  color: var(--color-slate);
  font-size: 0.82rem;
}

.day-period {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) 44px;
  align-items: center;
  gap: 8px;
}

.day-add {
  align-self: flex-start;
  color: var(--text-accent);
  text-transform: none;
}

/* Formulário de novo agendamento */
.manual-panel {
  scroll-margin-top: 84px;
}

.manual-slots {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(76px, 1fr));
  gap: 8px;
  margin: 12px 0 20px;
}

.day-period :deep(.v-field__input),
.list-filter-row :deep(input[type="date"]) {
  padding-inline: 10px 6px;
}

/* O menu lateral ocupa a altura toda, à frente do cabeçalho. */
@media (min-width: 961px) {
  .admin-navigation {
    z-index: 1005;
    overflow-y: auto;
  }
}

/* Menu inferior: tablets e celulares, em pé ou deitados */
@media (max-width: 960px) {
  .admin-content {
    padding: 24px max(16px, env(safe-area-inset-right))
      calc(96px + env(safe-area-inset-bottom))
      max(16px, env(safe-area-inset-left));
  }

  .admin-intro .logout-button,
  .calendar-toolbar > div:first-child {
    display: none;
  }

  .calendar-legend {
    flex-wrap: wrap;
    margin-left: 0;
  }

  .calendar-actions {
    justify-content: flex-start;
  }

  .admin-navigation {
    position: fixed;
    z-index: 10;
    right: 0;
    bottom: 0;
    left: 0;
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 2px;
    margin: 0;
    padding: 4px max(4px, env(safe-area-inset-right))
      max(4px, env(safe-area-inset-bottom)) max(4px, env(safe-area-inset-left));
    border-width: 1px 0 0;
  }

  .admin-nav-item,
  .admin-nav-more {
    display: flex;
    min-width: 0;
    min-height: 56px;
    flex-direction: column;
    gap: 3px;
    padding-inline: 2px;
    border-radius: 8px;
    font-size: clamp(0.625rem, 2.9vw, 0.78rem);
  }

  .admin-nav-item span,
  .admin-nav-more span {
    overflow: hidden;
    max-width: 100%;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .admin-nav-item--desktop-only,
  .admin-logout-nav {
    display: none;
  }
}

@media (max-width: 600px) {
  .admin-content {
    padding-inline: max(12px, env(safe-area-inset-left))
      max(12px, env(safe-area-inset-right));
  }

  .calendar-toolbar,
  .calendar-actions {
    width: 100%;
  }

  .calendar-actions {
    display: grid;
    grid-template-columns: 48px minmax(0, 1fr) 48px;
  }

  .calendar-actions > .v-btn {
    min-width: 0;
    padding-inline: 10px;
  }

  .list-toolbar .calendar-actions {
    grid-template-columns: repeat(auto-fit, minmax(148px, 1fr));
  }

  .calendar-tip {
    width: 100%;
    margin-left: 0;
  }

  .calendar-actions > .view-toggle,
  .calendar-shell .clients-toggle-button {
    width: 100%;
    grid-column: 1 / -1;
  }

  .view-toggle .v-btn {
    flex: 1 1 0;
  }

  .appointment-edit-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}

/* Celular deitado: a barra inferior ocupa menos altura. */
@media (max-width: 960px) and (max-height: 480px) {
  .admin-nav-item,
  .admin-nav-more {
    min-height: 44px;
    flex-direction: row;
    gap: 6px;
  }

  .admin-content {
    padding-top: 16px;
    padding-bottom: calc(68px + env(safe-area-inset-bottom));
  }
}

/* Telas que seguem a base de panel.css */
.lunch-card .save-button {
  width: 100%;
  max-width: 420px;
  margin-top: 0;
}

.panel--fill {
  height: 100%;
}

.customer-search {
  margin-bottom: 14px;
}

.exception-mode {
  display: flex;
  margin-bottom: 18px;
}
</style>
