<script setup lang="ts">
import type { Booking } from "../composables/useBooking";
import { formatMoney, formatTime } from "../utils/format";
import ServicePicker from "./ServicePicker.vue";

/** Serviços, resumo da escolha e, no espaço reservado, a forma de confirmar. */
defineProps<{ booking: Booking }>();
</script>

<template>
  <section class="panel panel--form" aria-labelledby="services-title">
    <header class="panel-heading">
      <span class="panel-icon" aria-hidden="true"
        ><v-icon icon="mdi-content-cut"
      /></span>
      <div>
        <h2 id="services-title">Serviços</h2>
        <p>Escolha um ou mais</p>
      </div>
    </header>

    <p
      class="services-choice"
      :class="{ 'services-choice--problem': booking.problem }"
      aria-live="polite"
    >
      <template v-if="booking.problem">{{ booking.problem }}</template>
      <template v-else-if="booking.time"
        >Seu horário:
        <strong
          >{{ booking.dayLabel }} às {{ formatTime(booking.time) }}</strong
        ></template
      >
      <template v-else>Toque em um horário livre para começar.</template>
    </p>

    <p
      v-if="
        !booking.loading && !booking.errorMessage && !booking.services.length
      "
      class="panel-empty"
    >
      O catálogo ainda não possui serviços cadastrados.
    </p>
    <ServicePicker v-model="booking.serviceIds" :services="booking.services" />

    <div v-if="booking.selectedServices.length" class="services-total">
      <span
        >{{ booking.selectedServices.map((item) => item.name).join(" · ") }} ·
        {{ booking.totalDuration }} min</span
      >
      <strong>{{ formatMoney(booking.totalPrice) }}</strong>
    </div>
    <slot />
  </section>
</template>

<style scoped>
.services-choice {
  margin: 0 0 16px;
  padding: 12px 14px;
  border: 1px solid rgba(var(--color-steel-blue-rgb), 0.35);
  border-radius: var(--radius-control);
  background: rgba(var(--color-steel-blue-rgb), 0.1);
  color: var(--text-note);
  font-size: 0.88rem;
  line-height: 1.5;
}
.services-choice strong {
  color: var(--color-paper);
}
.services-choice--problem {
  border-color: rgba(var(--danger-line-rgb), 0.6);
  background: rgba(var(--danger-fill-rgb), 0.16);
  color: var(--text-danger);
}
.services-total {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-top: 18px;
  color: var(--panel-muted);
  font-size: 0.86rem;
}
.services-total span {
  min-width: 0;
  overflow-wrap: anywhere;
}
.services-total strong {
  flex: none;
  color: var(--color-paper);
  font-size: 1.15rem;
}
</style>
