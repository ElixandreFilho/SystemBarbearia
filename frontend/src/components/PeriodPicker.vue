<script setup lang="ts">
import { computed } from "vue";

import {
  MONTHS,
  PERIOD_KINDS,
  newPeriod,
  periodLabel,
  rangeOf,
  shiftPeriod,
  type Period,
} from "../utils/period";

/** Escolha de dia, 7 dias, mês, ano, tudo ou datas livres. */
const period = defineModel<Period>({ required: true });

const year = computed(() => Number(period.value.anchor.slice(0, 4)));
const month = computed(() => Number(period.value.anchor.slice(5, 7)));
const years = computed(() => {
  const current = new Date().getFullYear();
  const first = Math.min(current - 5, year.value);
  const last = Math.max(current + 1, year.value);
  return Array.from({ length: last - first + 1 }, (_, index) => last - index);
});

const valueOf = (event: Event) =>
  (event.target as HTMLInputElement | HTMLSelectElement).value;

function setAnchor(value: string) {
  if (value) period.value = { ...period.value, anchor: value };
}

function setMonth(nextYear: number, nextMonth: number) {
  setAnchor(`${nextYear}-${String(nextMonth).padStart(2, "0")}-01`);
}

/** Se uma ponta passar da outra, as duas andam juntas. */
function setEdge(edge: "from" | "to", value: string) {
  if (!value) return;
  const next = { ...period.value, [edge]: value };
  if (next.from > next.to) next.from = next.to = value;
  period.value = next;
}
</script>

<template>
  <div class="period-picker">
    <div class="period-kinds" role="group" aria-label="Período">
      <button
        v-for="kind in PERIOD_KINDS"
        :key="kind.value"
        type="button"
        :aria-pressed="period.kind === kind.value"
        @click="period = newPeriod(kind.value, rangeOf(period))"
      >
        {{ kind.label }}
      </button>
    </div>
    <div v-if="period.kind === 'custom'" class="period-custom">
      <label
        >De
        <input
          type="date"
          :value="period.from"
          @change="setEdge('from', valueOf($event))"
      /></label>
      <label
        >até
        <input
          type="date"
          :value="period.to"
          @change="setEdge('to', valueOf($event))"
      /></label>
    </div>
    <div v-else-if="period.kind !== 'all'" class="period-value">
      <button
        class="period-step"
        type="button"
        aria-label="Período anterior"
        @click="period = shiftPeriod(period, -1)"
      >
        <v-icon icon="mdi-chevron-left" />
      </button>
      <input
        v-if="period.kind === 'day'"
        type="date"
        aria-label="Dia"
        :value="period.anchor"
        @change="setAnchor(valueOf($event))"
      />
      <strong v-else-if="period.kind === 'week'" aria-live="polite">{{
        periodLabel(period)
      }}</strong>
      <template v-else>
        <select
          v-if="period.kind === 'month'"
          aria-label="Mês"
          :value="month"
          @change="setMonth(year, Number(valueOf($event)))"
        >
          <option
            v-for="(name, index) in MONTHS"
            :key="name"
            :value="index + 1"
          >
            {{ name }}
          </option>
        </select>
        <select
          aria-label="Ano"
          :value="year"
          @change="setMonth(Number(valueOf($event)), month)"
        >
          <option v-for="item in years" :key="item" :value="item">
            {{ item }}
          </option>
        </select>
      </template>
      <button
        class="period-step"
        type="button"
        aria-label="Próximo período"
        @click="period = shiftPeriod(period, 1)"
      >
        <v-icon icon="mdi-chevron-right" />
      </button>
    </div>
  </div>
</template>

<style scoped>
.period-picker {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  color: var(--color-paper);
  color-scheme: var(--scheme);
  font-size: 0.84rem;
}

.period-kinds {
  display: grid;
  flex: 1 1 380px;
  grid-template-columns: repeat(6, minmax(0, auto));
  overflow: hidden;
  border: 1px solid rgba(var(--color-steel-blue-rgb), 0.55);
  border-radius: 10px;
  background: var(--control-bg);
}

.period-kinds button {
  min-height: 44px;
  padding: 0 10px;
  border: 0;
  background: transparent;
  color: var(--text-note);
  cursor: pointer;
  font-weight: 600;
}

.period-kinds button:hover {
  background: rgba(var(--color-steel-blue-rgb), 0.16);
}

.period-kinds button[aria-pressed="true"] {
  background: var(--color-action);
  color: var(--on-action);
}

.period-kinds button:focus-visible {
  outline: 2px solid var(--text-accent);
  outline-offset: -3px;
}

.period-value,
.period-custom {
  display: flex;
  min-width: 0;
  flex: 1 1 300px;
  align-items: center;
  gap: 8px;
}

.period-value > :not(.period-step) {
  min-width: 0;
  flex: 1 1 0;
}

.period-value strong {
  text-align: center;
}

.period-custom label {
  display: flex;
  min-width: 0;
  flex: 1;
  align-items: center;
  gap: 8px;
}

.period-picker input,
.period-picker select,
.period-step {
  min-height: 44px;
  border: 1px solid rgba(var(--color-steel-blue-rgb), 0.55);
  border-radius: 10px;
  background: var(--option-bg);
  color: var(--color-paper);
}

.period-picker input,
.period-picker select {
  width: 100%;
  min-width: 0;
  padding: 0 10px;
}

.period-picker select {
  min-width: 70px;
  padding-inline: 8px 4px;
  appearance: auto;
}

/* "Fevereiro" precisa de mais espaço que "2026". */
.period-value > select[aria-label="Mês"] {
  min-width: 108px;
  flex-grow: 2;
}

.period-step {
  display: grid;
  width: 44px;
  flex: none;
  place-items: center;
  cursor: pointer;
}

.period-step:hover {
  background: rgba(var(--color-steel-blue-rgb), 0.3);
}

.period-picker input:focus-visible,
.period-picker select:focus-visible,
.period-step:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

@media (max-width: 480px) {
  .period-kinds {
    flex-basis: 100%;
    grid-template-columns: repeat(3, 1fr);
  }

  .period-custom {
    flex-basis: 100%;
  }

  .period-custom label {
    display: grid;
    gap: 4px;
  }
}
</style>
