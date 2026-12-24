<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";

import { addDays, parseDate } from "../utils/format";

/** Dias em que o cliente pode agendar, de hoje até o limite definido nas configurações. */
const props = defineProps<{ today: string; daysAhead: number }>();
const selected = defineModel<string>({ required: true });

const days = computed(() =>
  Array.from({ length: props.daysAhead + 1 }, (_, index) => {
    const value = addDays(props.today, index);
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

// Com muitos dias a faixa rola: o escolhido fica sempre à vista.
const strip = ref<HTMLElement | null>(null);
watch(
  () => [selected.value, props.daysAhead],
  async () => {
    await nextTick();
    const button = strip.value?.querySelector<HTMLElement>(
      ".day-button--selected",
    );
    if (strip.value && button)
      strip.value.scrollLeft =
        button.offsetLeft - (strip.value.clientWidth - button.offsetWidth) / 2;
  },
  { immediate: true, flush: "post" },
);
</script>

<template>
  <div
    ref="strip"
    class="day-grid"
    role="group"
    aria-label="Dia do atendimento"
  >
    <button
      v-for="day in days"
      :key="day.value"
      class="day-button"
      :class="{ 'day-button--selected': selected === day.value }"
      type="button"
      :aria-pressed="selected === day.value"
      :aria-label="day.fullLabel"
      @click="selected = day.value"
    >
      <span>{{ day.weekday }}</span>
      <strong>{{ day.label }}</strong>
    </button>
  </div>
</template>

<style scoped>
.day-grid {
  position: relative;
  display: grid;
  grid-auto-columns: minmax(68px, 1fr);
  grid-auto-flow: column;
  gap: 8px;
  margin: 0 -3px 14px;
  padding: 3px 3px 6px;
  overflow-x: auto;
  scroll-snap-type: x proximity;
}

.day-button {
  display: grid;
  min-height: 60px;
  place-content: center;
  gap: 2px;
  border: 1px solid rgba(var(--color-steel-blue-rgb), 0.42);
  border-radius: var(--radius-control);
  background: var(--control-bg);
  color: var(--color-paper);
  cursor: pointer;
  scroll-snap-align: start;
  text-align: center;
}

.day-button span {
  font-size: 0.75rem;
  text-transform: capitalize;
}

.day-button:hover {
  background: rgba(var(--color-steel-blue-rgb), 0.16);
}

.day-button--selected,
.day-button--selected:hover {
  border-color: var(--color-steel-blue);
  background: var(--color-action);
  color: var(--on-action);
}

.day-button:focus-visible {
  outline: 2px solid var(--color-steel-blue);
  outline-offset: 2px;
}
</style>
