<script setup lang="ts">
import { computed } from "vue";

/** Colunas simples em HTML: cada valor fica escrito, então dispensa tooltip. */
const props = defineProps<{
  items: { label: string; name: string; value: number }[];
}>();

const max = computed(() => Math.max(1, ...props.items.map((i) => i.value)));
</script>

<template>
  <ul class="columns">
    <li v-for="item in items" :key="item.label">
      <span class="columns-plot" aria-hidden="true">
        <b>{{ item.value || "" }}</b>
        <i
          :class="{ peak: item.value === max }"
          :style="{ height: `${(item.value / max) * 100}%` }"
        />
      </span>
      <span class="columns-label" aria-hidden="true">{{ item.label }}</span>
      <span class="sr-only"
        >{{ item.name }}: {{ item.value }} atendimento(s)</span
      >
    </li>
  </ul>
</template>

<style scoped>
.columns {
  display: flex;
  gap: 4px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.columns li {
  position: relative;
  min-width: 0;
  flex: 1 1 0;
  text-align: center;
}
.columns-plot {
  display: flex;
  height: 168px;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  border-bottom: 1px solid rgba(var(--color-slate-rgb), 0.35);
}
.columns-plot b {
  margin-bottom: 4px;
  color: var(--color-paper);
  font-size: 0.72rem;
  font-weight: 600;
}
.columns-plot i {
  width: min(24px, 80%);
  flex: 0 1 auto;
  border-radius: 4px 4px 0 0;
  background: var(--bar-soft);
}
.columns-plot i.peak {
  background: var(--bar-strong);
}
.columns-label {
  display: block;
  margin-top: 8px;
  color: var(--text-muted);
  font-size: 0.7rem;
  white-space: nowrap;
}
</style>
