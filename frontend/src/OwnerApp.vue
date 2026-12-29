<script setup lang="ts">
import { ref } from "vue";

import AuthCard from "./components/AuthCard.vue";
import OwnerShops from "./components/OwnerShops.vue";
import PasswordField from "./components/PasswordField.vue";
import ThemeToggle from "./components/ThemeToggle.vue";
import { ApiError } from "./services/api";
import { useOwnerStore } from "./stores/owner";
import { useThemeStore } from "./stores/theme";
import { errorText } from "./utils/format";

const SYSTEM_NAME = "Administração do sistema";

const owner = useOwnerStore();
useThemeStore();
const ready = ref(false);
const email = ref("");
const password = ref("");
const errorMessage = ref("");
const loading = ref(false);

document.title = SYSTEM_NAME;
void owner
  .renew()
  .catch((error) => {
    errorMessage.value = errorText(error, "Não foi possível abrir a sessão.");
  })
  .finally(() => {
    ready.value = true;
  });

async function submit() {
  loading.value = true;
  errorMessage.value = "";
  try {
    await owner.login(email.value, password.value);
    password.value = "";
  } catch (error) {
    errorMessage.value =
      error instanceof ApiError && error.status === 401
        ? "E-mail ou senha incorretos."
        : errorText(error, "Não foi possível entrar.");
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <v-app>
    <v-app-bar v-if="owner.accessToken" class="global-app-bar">
      <v-app-bar-title class="global-brand"
        ><span class="global-brand-mark" aria-hidden="true"
          ><v-icon icon="mdi-shield-account-outline" size="17" /></span
        ><span class="global-brand-name">Administração</span></v-app-bar-title
      >
      <div class="global-actions">
        <ThemeToggle />
        <v-btn class="global-login" @click="owner.logout">Sair</v-btn>
      </div>
    </v-app-bar>
    <v-main v-if="ready">
      <OwnerShops v-if="owner.accessToken" />
      <AuthCard
        v-else
        icon="mdi-shield-account-outline"
        :brand="SYSTEM_NAME"
        title="Entrar"
        subtitle="Acesso do dono do sistema"
        :error="errorMessage"
      >
        <v-form @submit.prevent="submit">
          <v-text-field
            v-model="email"
            label="E-mail"
            type="email"
            prepend-inner-icon="mdi-email-outline"
            variant="outlined"
            autocomplete="username"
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
      </AuthCard>
    </v-main>
  </v-app>
</template>
