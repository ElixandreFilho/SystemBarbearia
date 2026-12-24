<script setup lang="ts">
import { computed } from "vue";

import { useThemeStore } from "../stores/theme";

const theme = useThemeStore();
const label = computed(() =>
  theme.isLight ? "Usar tema noturno" : "Usar tema claro",
);
</script>

<template>
  <button
    class="theme-toggle"
    type="button"
    :title="label"
    :aria-label="label"
    @click="theme.toggle"
  >
    <v-icon
      :icon="theme.isLight ? 'mdi-weather-night' : 'mdi-white-balance-sunny'"
      size="20"
    />
  </button>
</template>

<style scoped>
.theme-toggle {
  display: grid;
  width: 44px;
  height: 44px;
  flex: none;
  place-items: center;
  border: 1px solid rgba(var(--color-steel-blue-rgb), 0.42);
  border-radius: var(--radius-control);
  background: var(--control-bg);
  color: var(--color-paper);
  cursor: pointer;
}
.theme-toggle:hover {
  background: var(--item-hover);
}
.theme-toggle:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}
</style>
