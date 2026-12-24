<script setup lang="ts">
import { formatDateLabel, formatTime } from "../utils/format";
import { readDraft } from "../utils/bookingDraft";

/** Lembra, nas telas de entrada, o horário escolhido na agenda. */
defineProps<{ action: string }>();
const draft = readDraft();
</script>

<template>
  <p v-if="draft" class="draft-note">
    <v-icon icon="mdi-calendar-clock" size="20" aria-hidden="true" />
    <span
      ><strong
        >{{ formatDateLabel(draft.date) }} às
        {{ formatTime(draft.time) }}</strong
      >{{ action }} para confirmar este horário.</span
    >
  </p>
</template>

<style scoped>
.draft-note {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 0 0 20px;
  padding: 12px 14px;
  border: 1px solid rgba(var(--color-steel-blue-rgb), 0.45);
  border-radius: var(--radius-control);
  background: rgba(var(--color-steel-blue-rgb), 0.14);
  color: var(--text-note);
  font-size: 0.84rem;
  line-height: 1.45;
}
.draft-note strong {
  display: block;
  color: var(--color-paper);
}
</style>
