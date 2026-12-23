<script setup lang="ts">
/** Aviso preso à tela: continua visível com a página rolada ou com um modal aberto. */
defineProps<{ error: string; success: string }>();
const emit = defineEmits<{ dismiss: [] }>();
</script>

<template>
  <v-snackbar
    :model-value="Boolean(error || success)"
    :timeout="-1"
    location="top"
    :z-index="3000"
    :color="error ? '#8f2f27' : '#1c6b47'"
    class="app-toast"
    :role="error ? 'alert' : 'status'"
  >
    {{ error || success }}
    <template #actions>
      <v-btn
        icon="mdi-close"
        variant="text"
        aria-label="Fechar aviso"
        @click="emit('dismiss')"
      />
    </template>
  </v-snackbar>
</template>
