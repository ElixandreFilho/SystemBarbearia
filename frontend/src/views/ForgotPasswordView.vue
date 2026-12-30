<script setup lang="ts">
import { ref } from "vue";

import AuthCard from "../components/AuthCard.vue";
import { ApiError, apiRequest } from "../services/api";
import { useShopStore } from "../stores/shop";

// Sem envio de e-mail configurado, só a barbearia pode liberar uma nova senha.
const shop = useShopStore();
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
    :subtitle="
      shop.resetByEmail === false
        ? 'A barbearia libera uma nova senha para você'
        : 'Enviaremos as instruções para seu e-mail'
    "
    icon="mdi-lock-reset"
    :error="errorMessage"
    :success="successMessage"
  >
    <ol v-if="shop.resetByEmail === false" class="forgot-steps">
      <li>Fale com a barbearia e peça uma senha provisória.</li>
      <li>Você recebe a senha pelo WhatsApp. Ela vale por 24 horas.</li>
      <li>Entre com ela e crie a sua nova senha.</li>
    </ol>
    <v-form v-else @submit.prevent="submit">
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
    <p v-if="shop.resetByEmail !== false" class="forgot-note">
      Não cadastrou e-mail? Peça uma nova senha à barbearia pelo WhatsApp.
    </p>
    <template #links>
      <router-link to="/login">Voltar para o login</router-link>
    </template>
  </AuthCard>
</template>

<style scoped>
.forgot-steps {
  display: grid;
  gap: 12px;
  margin: 0;
  padding-left: 22px;
  color: var(--color-paper);
  font-size: 0.95rem;
  line-height: 1.5;
}

.forgot-note {
  margin: 16px 0 0;
  color: var(--text-muted);
  font-size: 0.85rem;
  text-align: center;
}
</style>
