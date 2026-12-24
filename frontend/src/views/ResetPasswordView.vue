<script setup lang="ts">
import { computed, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import { ApiError, apiRequest } from "../services/api";
import { useAuthStore } from "../stores/auth";
import AuthCard from "../components/AuthCard.vue";
import PasswordField from "../components/PasswordField.vue";

const route = useRoute();
const router = useRouter();
const auth = useAuthStore();
/** Presente quando a pessoa acabou de entrar com uma senha provisória. */
const { changeToken = "", identifier = "" } = history.state as {
  changeToken?: string;
  identifier?: string;
};
const password = ref("");
const confirmation = ref("");
const errorMessage = ref("");
const loading = ref(false);
const done = ref(false);
const token = computed(() => String(route.query.token ?? changeToken));

async function submit() {
  errorMessage.value = "";
  if (!token.value) {
    errorMessage.value = "Link de recuperação inválido.";
    return;
  }
  if (password.value.length < 8) {
    errorMessage.value = "A senha precisa ter pelo menos 8 caracteres.";
    return;
  }
  if (password.value !== confirmation.value) {
    errorMessage.value = "As senhas não coincidem.";
    return;
  }
  loading.value = true;
  try {
    await apiRequest("/auth/password-reset/confirm", {
      method: "POST",
      body: JSON.stringify({ token: token.value, password: password.value }),
    });
    done.value = true;
    if (!changeToken) return;
    // A senha já foi salva: se a entrada falhar, sobra o aviso com o link para o login.
    await auth
      .login({ identifier, password: password.value })
      .then(() => router.replace(auth.homePath))
      .catch(() => undefined);
  } catch (error) {
    errorMessage.value =
      error instanceof ApiError
        ? error.message
        : "Não foi possível redefinir a senha.";
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <AuthCard
    :title="changeToken ? 'Crie sua senha' : 'Nova senha'"
    :subtitle="
      changeToken
        ? 'A senha provisória só serve para este acesso'
        : 'Escolha uma senha segura para sua conta'
    "
    icon="mdi-lock-check-outline"
    :error="errorMessage"
    :success="done ? 'Senha alterada. Entre com a nova senha.' : ''"
  >
    <v-form v-if="!done" @submit.prevent="submit">
      <PasswordField
        v-model="password"
        label="Nova senha"
        prepend-inner-icon="mdi-lock-outline"
        variant="outlined"
        autocomplete="new-password"
        hint="Mínimo de 8 caracteres"
        persistent-hint
        required
      />
      <PasswordField
        v-model="confirmation"
        label="Confirmar senha"
        prepend-inner-icon="mdi-lock-outline"
        variant="outlined"
        autocomplete="new-password"
        hide-details="auto"
        required
      />
      <v-btn type="submit" block class="save-button" :loading="loading"
        >Salvar nova senha</v-btn
      >
    </v-form>
    <template #links>
      <router-link to="/login">Voltar para o login</router-link>
    </template>
  </AuthCard>
</template>
