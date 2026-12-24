<script setup lang="ts">
import type { Service } from "../types/booking";
import { formatMoney } from "../utils/format";

defineProps<{ services: Service[] }>();
const selected = defineModel<string[]>({ required: true });

function toggle(id: string) {
  selected.value = selected.value.includes(id)
    ? selected.value.filter((item) => item !== id)
    : [...selected.value, id];
}
</script>

<template>
  <div class="service-grid">
    <button
      v-for="service in services"
      :key="service.id"
      class="service-card"
      :class="{ 'service-card--selected': selected.includes(service.id) }"
      :aria-pressed="selected.includes(service.id)"
      :aria-label="`${service.name}, ${service.duration_minutes} minutos, ${formatMoney(service.price_cents)}`"
      type="button"
      @click="toggle(service.id)"
    >
      <span class="service-check">
        <v-icon
          :icon="selected.includes(service.id) ? 'mdi-check' : 'mdi-plus'"
          size="18"
        />
      </span>
      <span class="service-content">
        <strong>{{ service.name }}</strong>
        <small v-if="service.description">{{ service.description }}</small>
      </span>
      <span class="service-meta">
        <b>{{ formatMoney(service.price_cents) }}</b>
        <small>{{ service.duration_minutes }} min</small>
      </span>
    </button>
  </div>
</template>

<style scoped>
/* Mesmo cartão das listas do painel, com a marcação de escolhido. */
.service-grid {
  display: grid;
  gap: 10px;
}
.service-card {
  display: grid;
  width: 100%;
  min-width: 0;
  min-height: 64px;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 14px;
  padding: 12px 14px;
  border: 1px solid rgba(var(--color-slate-rgb), 0.24);
  border-radius: 9px;
  background: var(--item-bg);
  color: var(--color-paper);
  cursor: pointer;
  text-align: left;
  transition:
    border-color var(--motion-fast),
    background-color var(--motion-fast);
}
.service-card:hover {
  border-color: rgba(var(--color-steel-blue-rgb), 0.72);
  background: var(--item-hover);
}
.service-card--selected,
.service-card--selected:hover {
  border-color: var(--color-steel-blue);
  background: rgba(var(--color-steel-blue-rgb), 0.24);
}
.service-card:focus-visible {
  outline: 2px solid var(--color-steel-blue);
  outline-offset: 2px;
}
.service-check {
  display: grid;
  width: 28px;
  height: 28px;
  place-items: center;
  border: 1px solid rgba(var(--color-steel-blue-rgb), 0.62);
  border-radius: 8px;
  color: var(--text-accent);
}
.service-card--selected .service-check {
  border-color: var(--color-action);
  background: var(--color-action);
  color: var(--on-action);
}
.service-content {
  display: grid;
  min-width: 0;
  gap: 3px;
  overflow-wrap: anywhere;
}
.service-content strong {
  font-size: 0.92rem;
  font-weight: 600;
}
.service-card small {
  color: var(--panel-muted);
  font-size: 0.78rem;
  line-height: 1.4;
}
.service-meta {
  display: grid;
  justify-items: end;
  gap: 3px;
  white-space: nowrap;
}
.service-meta b {
  color: var(--color-paper);
  font-size: 0.92rem;
  font-weight: 600;
}
@media (max-width: 360px) {
  .service-card {
    gap: 10px;
    padding-inline: 10px;
  }
}
</style>
