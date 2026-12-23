<script setup lang="ts">
import { ref } from "vue";

const visible = ref(false);
</script>

<template>
  <v-text-field :type="visible ? 'text' : 'password'">
    <template #append-inner>
      <button
        class="password-toggle"
        type="button"
        :aria-label="visible ? 'Ocultar senha' : 'Mostrar senha'"
        :aria-pressed="visible"
        @mousedown.prevent
        @click.stop="visible = !visible"
      >
        <v-icon
          :icon="visible ? 'mdi-eye-off-outline' : 'mdi-eye-outline'"
          size="22"
        />
      </button>
    </template>
  </v-text-field>
</template>

<style scoped>
.password-toggle {
  display: grid;
  width: 44px;
  height: 44px;
  margin-inline-end: -8px;
  place-items: center;
  border: 0;
  background: transparent;
  color: inherit;
  cursor: pointer;
}
</style>
