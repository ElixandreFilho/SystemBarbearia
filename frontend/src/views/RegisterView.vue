<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";

import { ApiError } from "../services/api";
import { useAuthStore } from "../stores/auth";
import AuthCard from "../components/AuthCard.vue";
import DraftNote from "../components/DraftNote.vue";
import PasswordField from "../components/PasswordField.vue";

const router = useRouter();
const auth = useAuthStore();
const fullName = ref("");
const email = ref("");
const phone = ref("");
const password = ref("");
const errorMessage = ref("");
const loading = ref(false);

async function submit() {
  if (!email.value.trim() && !phone.value.trim()) {
    errorMessage.value = "Informe e-mail ou telefone para entrar depois.";
    return;
  }
  loading.value = true;
  errorMessage.value = "";
  try {
    await auth.register({
      full_name: fullName.value,
      email: email.value || undefined,
      phone: phone.value || undefined,
      password: password.value,
    });
    await router.push(auth.homePath);
  } catch (error) {
    errorMessage.value =
      error instanceof ApiError
        ? error.message
        : "Não foi possível criar sua conta";
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <AuthCard
    title="Criar conta"
    subtitle="Informe seus dados para começar"
    icon="mdi-account-plus-outline"
    :error="errorMessage"
  >
    <DraftNote action="Crie sua conta" />
    <v-form @submit.prevent="submit">
      <v-text-field
        v-model="fullName"
        label="Nome completo"
        prepend-inner-icon="mdi-account-outline"
        variant="outlined"
        autocomplete="name"
        hide-details="auto"
        required
      />
      <v-text-field
        v-model="email"
        label="E-mail"
        prepend-inner-icon="mdi-email-outline"
        variant="outlined"
        type="email"
        autocomplete="email"
        hide-details="auto"
      />
      <v-text-field
        v-model="phone"
        label="Telefone"
        prepend-inner-icon="mdi-phone-outline"
        variant="outlined"
        type="tel"
        autocomplete="tel"
        hide-details="auto"
      />
      <PasswordField
        v-model="password"
        label="Senha"
        prepend-inner-icon="mdi-lock-outline"
        variant="outlined"
        autocomplete="new-password"
        minlength="8"
        hint="Mínimo de 8 caracteres"
        persistent-hint
        required
      />
      <v-btn type="submit" block class="save-button" :loading="loading"
        >Criar conta</v-btn
      >
    </v-form>
    <template #links>
      <router-link to="/login">Já tenho uma conta</router-link>
      <router-link to="/">Ver horários disponíveis</router-link>
    </template>
  </AuthCard>
</template>
