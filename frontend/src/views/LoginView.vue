<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";

import { ApiError } from "../services/api";
import { useAuthStore } from "../stores/auth";
import { clearDraft } from "../utils/bookingDraft";
import { errorText } from "../utils/format";
import AuthCard from "../components/AuthCard.vue";
import DraftNote from "../components/DraftNote.vue";
import PasswordField from "../components/PasswordField.vue";

const router = useRouter();
const auth = useAuthStore();
const identifier = ref("");
const password = ref("");
const errorMessage = ref("");
const loading = ref(false);

async function submit() {
  loading.value = true;
  errorMessage.value = "";
  try {
    const changeToken = await auth.login({
      identifier: identifier.value,
      password: password.value,
    });
    if (changeToken) {
      // Pelo estado da navegação, e não pelo endereço, que ficaria no histórico.
      await router.push({
        path: "/reset-password",
        state: { changeToken, identifier: identifier.value },
      });
      return;
    }
    // A escolha feita na agenda só serve para clientes.
    if (auth.user?.role === "ADMIN") clearDraft();
    await router.push(auth.homePath);
  } catch (error) {
    errorMessage.value =
      error instanceof ApiError && error.status === 401
        ? "Usuário, telefone, e-mail ou senha incorretos."
        : errorText(error, "Não foi possível entrar.");
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <AuthCard title="Entrar" subtitle="Acesse sua conta" :error="errorMessage">
    <DraftNote action="Entre" />
    <v-form @submit.prevent="submit">
      <v-text-field
        v-model="identifier"
        label="Usuário, telefone ou e-mail"
        prepend-inner-icon="mdi-account-outline"
        variant="outlined"
        autocomplete="username"
        autocapitalize="none"
        spellcheck="false"
        hide-details="auto"
        required
      />
      <PasswordField
        v-model="password"
        label="Senha"
        prepend-inner-icon="mdi-lock-outline"
        variant="outlined"
        autocomplete="current-password"
        hide-details="auto"
        required
      />
      <v-btn type="submit" block class="save-button" :loading="loading"
        >Entrar</v-btn
      >
    </v-form>
    <template #links>
      <router-link to="/recuperar-senha">Esqueci minha senha</router-link>
      <router-link to="/cadastro">Criar conta</router-link>
      <router-link to="/">Ver horários disponíveis</router-link>
    </template>
  </AuthCard>
</template>
