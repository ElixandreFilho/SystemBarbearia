<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { apiRequest } from "../services/api";
import { useAuthStore } from "../stores/auth";
import { useWhatsappStore } from "../stores/whatsapp";
import { errorText, formatDateLabel, formatTime } from "../utils/format";
import WhatsAppLink from "./WhatsAppLink.vue";

export interface ConflictingAppointment {
  id: string;
  customer_name: string;
  customer_phone: string | null;
  service_names: string[];
  date: string;
  start_time: string;
}

/** Clientes marcados em dias que o barbeiro fechou: cancelar e avisar cada um. */
const props = defineProps<{
  open: boolean;
  appointments: ConflictingAppointment[];
  cancellationMessage: (appointment: ConflictingAppointment) => string;
}>();
const emit = defineEmits<{ close: []; changed: [] }>();

const auth = useAuthStore();
const whatsapp = useWhatsappStore();
// Cópia da abertura: quem foi cancelado continua na lista até o barbeiro avisar e fechar.
const items = ref<ConflictingAppointment[]>([]);
const cancelled = ref(new Set<string>());
const busy = ref<string | null>(null);
const errorMessage = ref("");
const remaining = computed(() =>
  items.value.filter((item) => !cancelled.value.has(item.id)),
);

watch(
  () => props.open,
  (open) => {
    if (!open) return;
    items.value = [...props.appointments];
    cancelled.value = new Set();
    errorMessage.value = "";
  },
  { immediate: true },
);

async function cancel(targets: ConflictingAppointment[], id: string) {
  const question =
    id === "all"
      ? `Cancelar ${targets.length} agendamentos?`
      : `Cancelar o horário de ${targets[0].customer_name}?`;
  if (!window.confirm(question)) return;
  busy.value = id;
  errorMessage.value = "";
  try {
    for (const item of targets) {
      await apiRequest(
        `/admin/appointments/${item.id}/cancel`,
        {
          method: "PATCH",
          body: JSON.stringify({ reason: "Barbearia fechada neste horário" }),
        },
        auth.accessToken ?? undefined,
      );
      cancelled.value = new Set(cancelled.value).add(item.id);
    }
  } catch (error) {
    errorMessage.value = errorText(error, "Não foi possível cancelar.");
  } finally {
    busy.value = null;
    emit("changed");
  }
}
</script>

<template>
  <v-dialog
    :model-value="open"
    max-width="540"
    scrollable
    aria-label="Clientes marcados em horários fechados"
    @update:model-value="(value: boolean) => !value && emit('close')"
  >
    <v-card class="confirmation-dialog conflicts">
      <v-card-title class="dialog-title-row"
        ><span>Clientes já marcados</span
        ><v-btn
          icon="mdi-close"
          variant="text"
          aria-label="Fechar"
          @click="emit('close')"
      /></v-card-title>
      <v-card-text>
        <p class="conflicts-note">
          Estes horários ficaram em dias ou períodos fechados, mas continuam
          marcados até você cancelar. Depois de cancelar, avise pelo WhatsApp.
        </p>
        <ul class="conflicts-list">
          <li v-for="item in items" :key="item.id" class="conflicts-item">
            <div>
              <strong>{{ item.customer_name }}</strong>
              <span
                >{{ formatDateLabel(item.date) }}, às
                {{ formatTime(item.start_time) }} ·
                {{ item.service_names.join(" + ") }}</span
              >
            </div>
            <div class="conflicts-actions">
              <template v-if="cancelled.has(item.id)">
                <span class="conflicts-done"
                  ><v-icon icon="mdi-check" size="17" aria-hidden="true" />
                  Cancelado</span
                >
                <v-btn
                  v-if="whatsapp.url(item.customer_phone)"
                  class="complete-button"
                  prepend-icon="mdi-whatsapp"
                  :aria-label="`Avisar ${item.customer_name} pelo WhatsApp`"
                  :href="
                    whatsapp.url(item.customer_phone, cancellationMessage(item))
                  "
                  target="_blank"
                  rel="noopener noreferrer"
                  >Avisar</v-btn
                >
                <span v-else class="conflicts-phone">{{
                  item.customer_phone || "Sem telefone"
                }}</span>
                <WhatsAppLink
                  retry
                  :phone="item.customer_phone"
                  :name="item.customer_name"
                  :message="cancellationMessage(item)"
                />
              </template>
              <template v-else>
                <v-btn
                  class="danger-outline-button"
                  :aria-label="`Cancelar o horário de ${item.customer_name}`"
                  :loading="busy === item.id"
                  :disabled="Boolean(busy)"
                  @click="cancel([item], item.id)"
                  >Cancelar horário</v-btn
                >
                <WhatsAppLink
                  :phone="item.customer_phone"
                  :name="item.customer_name"
                />
              </template>
            </div>
          </li>
        </ul>
        <p v-if="errorMessage" class="conflicts-error" role="alert">
          {{ errorMessage }}
        </p>
      </v-card-text>
      <v-card-actions>
        <v-btn class="secondary-button" @click="emit('close')">{{
          remaining.length ? "Agora não" : "Fechar"
        }}</v-btn>
        <v-btn
          v-if="remaining.length > 1"
          class="danger-button"
          :loading="busy === 'all'"
          :disabled="Boolean(busy)"
          @click="cancel(remaining, 'all')"
          >Cancelar todos</v-btn
        >
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.conflicts-note {
  margin: 0 0 14px;
  color: var(--text-muted);
  font-size: 0.86rem;
}

.conflicts-list {
  display: grid;
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.conflicts-item {
  display: grid;
  gap: 10px;
  padding: 12px;
  border: 1px solid var(--panel-line);
  border-radius: 9px;
  background: var(--item-solid);
}

.conflicts-item strong,
.conflicts-item div > span {
  overflow-wrap: anywhere;
}

.conflicts-item strong {
  display: block;
  color: var(--color-paper);
  font-size: 0.92rem;
}

.conflicts-item div > span {
  color: var(--text-muted);
  font-size: 0.8rem;
}

.conflicts-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
}

.conflicts-actions .conflicts-done {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--text-success);
  font-weight: 600;
}

.conflicts-error {
  margin: 12px 0 0;
  color: var(--text-danger);
  font-size: 0.86rem;
}
</style>
