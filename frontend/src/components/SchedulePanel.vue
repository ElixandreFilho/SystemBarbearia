<script setup lang="ts">
import { computed } from "vue";

import type { Booking } from "../composables/useBooking";
import type { SlotStatus } from "../types/booking";
import { formatTime } from "../utils/format";
import DayPicker from "./DayPicker.vue";

/** Dias e horários da barbearia, iguais para visitante e cliente. */
const props = defineProps<{ booking: Booking }>();
const emit = defineEmits<{ select: [] }>();

const LABELS: Record<Exclude<SlotStatus, "partial">, string> = {
  free: "Livre",
  busy: "Ocupado",
  short: "Não cabe",
};
const freeCount = computed(
  () => props.booking.slots.filter((slot) => slot.status === "free").length,
);
const hasPartial = computed(() =>
  props.booking.slots.some((slot) => slot.status === "partial"),
);

function select(time: string) {
  // eslint-disable-next-line vue/no-mutating-props
  props.booking.time = time;
  emit("select");
}
</script>

<template>
  <section class="panel" aria-labelledby="schedule-title">
    <header class="panel-heading">
      <span class="panel-icon" aria-hidden="true"
        ><v-icon icon="mdi-calendar-clock"
      /></span>
      <div>
        <h2 id="schedule-title">Horários</h2>
        <p>
          {{
            booking.updatedAt && !booking.errorMessage
              ? `Atualizado às ${booking.updatedAt}`
              : "Escolha o dia e o horário"
          }}
        </p>
      </div>
    </header>

    <DayPicker
      v-model="booking.day"
      :today="booking.rules.today"
      :days-ahead="booking.rules.booking_window_days"
    />

    <div v-if="booking.errorMessage" class="schedule-notice" role="alert">
      <span>{{ booking.errorMessage }}</span>
      <v-btn class="secondary-button" @click="booking.refresh"
        >Tentar de novo</v-btn
      >
    </div>
    <v-progress-linear
      v-if="booking.loading"
      indeterminate
      color="steel-blue"
      aria-label="Carregando horários"
    />
    <p
      v-else-if="!booking.slots.length && !booking.errorMessage"
      class="panel-empty"
    >
      Sem atendimento neste dia. Escolha outro.
    </p>
    <template v-else-if="booking.slots.length">
      <p class="schedule-count">
        <template v-if="freeCount"
          ><strong
            >{{ freeCount }}
            {{ freeCount === 1 ? "horário livre" : "horários livres" }}</strong
          >
          em {{ booking.dayLabel }}</template
        >
        <template v-else
          >Nenhum horário livre em {{ booking.dayLabel }}.</template
        >
      </p>
      <div class="slot-grid" role="group" aria-label="Horários do dia">
        <button
          v-for="slot in booking.slots"
          :key="slot.time"
          type="button"
          class="slot"
          :class="[
            `slot--${slot.status}`,
            { 'slot--selected': booking.time === slot.time },
          ]"
          :disabled="slot.status === 'busy' || slot.status === 'short'"
          :aria-pressed="booking.time === slot.time"
          @click="select(slot.time)"
        >
          <strong>{{ formatTime(slot.time) }}</strong>
          <span>{{
            slot.status === "partial"
              ? `só ${slot.minutes} min`
              : LABELS[slot.status]
          }}</span>
        </button>
      </div>
      <p v-if="hasPartial" class="schedule-legend">
        Nos horários tracejados não cabem todos os serviços: dá para marcar só
        uma parte.
      </p>
    </template>
  </section>
</template>

<style scoped>
.schedule-count {
  margin: 0 0 14px;
  color: var(--panel-muted);
  font-size: 0.88rem;
}
.schedule-count strong {
  color: var(--color-paper);
}
.schedule-legend {
  margin: 14px 0 0;
  color: var(--panel-muted);
  font-size: 0.8rem;
}
.schedule-notice {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
  color: var(--text-danger);
  font-size: 0.88rem;
}
.slot-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(88px, 1fr));
  gap: 8px;
}
.slot {
  display: grid;
  min-height: 58px;
  place-content: center;
  gap: 2px;
  border: 1px solid rgba(var(--success-rgb), 0.6);
  border-radius: var(--radius-control);
  background: rgba(var(--success-rgb), 0.12);
  color: var(--color-paper);
  cursor: pointer;
  text-align: center;
  transition:
    border-color var(--motion-fast),
    background-color var(--motion-fast);
}
.slot strong {
  font-size: 0.95rem;
  font-weight: 600;
}
.slot span {
  color: var(--text-success);
  font-size: 0.75rem;
}
.slot:not(:disabled):hover {
  background: rgba(var(--success-rgb), 0.24);
}
.slot:focus-visible {
  outline: 2px solid var(--color-steel-blue);
  outline-offset: 2px;
}
.slot--partial {
  border-color: var(--color-steel-blue);
  border-style: dashed;
  background: rgba(var(--color-steel-blue-rgb), 0.12);
}
.slot--partial span {
  color: var(--text-accent);
}
.slot--partial:not(:disabled):hover {
  background: rgba(var(--color-steel-blue-rgb), 0.24);
}
.slot:disabled {
  border-color: rgba(var(--color-slate-rgb), 0.24);
  background: rgba(var(--color-ink-rgb), 0.4);
  color: var(--text-muted);
}
.slot:disabled span {
  color: inherit;
}
.slot--busy strong {
  text-decoration: line-through;
}
.slot--selected:not(:disabled),
.slot--selected:not(:disabled):hover {
  border-color: var(--color-steel-blue);
  background: var(--color-action);
  color: var(--on-action);
}
.slot--selected:not(:disabled) span {
  color: var(--on-action);
}
</style>
