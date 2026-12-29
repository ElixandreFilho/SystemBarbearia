<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";

import { ApiError, sendPhoto } from "../services/api";
import { useAuthStore } from "../stores/auth";
import { formatPhone } from "../utils/phone";
import AuthCard from "../components/AuthCard.vue";
import DraftNote from "../components/DraftNote.vue";
import PasswordField from "../components/PasswordField.vue";
import PhotoPicker from "../components/PhotoPicker.vue";
import type { User } from "../types/auth";

const router = useRouter();
const auth = useAuthStore();
const fullName = ref("");
const phone = ref("");
const username = ref("");
const email = ref("");
const password = ref("");
const photo = ref<Blob | null>();
const errorMessage = ref("");
const loading = ref(false);

async function submit() {
  if (!phone.value.trim()) {
    errorMessage.value = "Informe seu telefone com DDD.";
    return;
  }
  loading.value = true;
  errorMessage.value = "";
  try {
    await auth.register({
      full_name: fullName.value,
      phone: phone.value,
      username: username.value.trim() || undefined,
      email: email.value || undefined,
      password: password.value,
    });
    // A conta já existe: se a foto falhar, a pessoa entra e pode colocá-la no perfil.
    if (photo.value)
      auth.user = await sendPhoto<User>(
        "/auth/me/avatar",
        photo.value,
        auth.accessToken ?? undefined,
      ).catch(() => auth.user);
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
      <PhotoPicker
        v-model="photo"
        class="register-photo"
        :name="fullName"
        label="foto de perfil"
        @failed="errorMessage = $event"
      />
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
        v-model="phone"
        label="Telefone com DDD"
        prepend-inner-icon="mdi-phone-outline"
        variant="outlined"
        type="tel"
        autocomplete="tel"
        placeholder="(85) 99999-0000"
        maxlength="30"
        hide-details="auto"
        required
        @blur="phone = formatPhone(phone)"
      />
      <v-text-field
        v-model="username"
        label="Nome de usuário (opcional)"
        prepend-inner-icon="mdi-at"
        variant="outlined"
        autocomplete="off"
        autocapitalize="none"
        spellcheck="false"
        maxlength="30"
        hint="Serve para entrar, como joao.silva"
        persistent-hint
      />
      <v-text-field
        v-model="email"
        label="E-mail (opcional)"
        prepend-inner-icon="mdi-email-outline"
        variant="outlined"
        type="email"
        autocomplete="email"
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

<style scoped>
.register-photo {
  margin-bottom: 18px;
}
</style>
