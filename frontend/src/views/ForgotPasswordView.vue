<script setup lang="ts">
import { ref } from "vue";

import AuthCard from "../components/AuthCard.vue";
import { ApiError, apiRequest } from "../services/api";

const email = ref("");
const errorMessage = ref("");
const successMessage = ref("");
const loading = ref(false);

async function submit() {
  loading.value = true;
  errorMessage.value = "";
  successMessage.value = "";
  try {
    const response = await apiRequest<{ message: string }>(
      "/auth/password-reset/request",
      {
        method: "POST",
        body: JSON.stringify({ email: email.value }),
      },
    );
    successMessage.value = response.message;
  } catch (error) {
    errorMessage.value =
      error instanceof ApiError
        ? error.message
        : "Não foi possível solicitar a recuperação.";
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <AuthCard
    title="Recuperar senha"
    subtitle="Enviaremos as instruções para seu e-mail"
    icon="mdi-lock-reset"
    :error="errorMessage"
    :success="successMessage"
  >
    <v-form @submit.prevent="submit">
      <v-text-field
        v-model="email"
        label="E-mail"
        prepend-inner-icon="mdi-email-outline"
        variant="outlined"
        type="email"
        autocomplete="email"
        hide-details="auto"
        required
      />
      <v-btn type="submit" block class="save-button" :loading="loading"
        >Enviar instruções</v-btn
      >
    </v-form>
    <p class="forgot-note">
      Não cadastrou e-mail? Peça uma nova senha à barbearia pelo WhatsApp.
    </p>
    <template #links>
      <router-link to="/login">Voltar para o login</router-link>
    </template>
  </AuthCard>
</template>

<style scoped>
.forgot-note {
  margin: 16px 0 0;
  color: var(--text-muted);
  font-size: 0.85rem;
  text-align: center;
}
</style>
