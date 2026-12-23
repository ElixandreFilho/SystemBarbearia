<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";

import { ApiError } from "../services/api";
import { useAuthStore } from "../stores/auth";
import { useShopStore } from "../stores/shop";
import { errorText } from "../utils/format";
import PasswordField from "../components/PasswordField.vue";

const router = useRouter();
const auth = useAuthStore();
const shop = useShopStore();
const identifier = ref("");
const password = ref("");
const errorMessage = ref("");
const loading = ref(false);

async function submit() {
  loading.value = true;
  errorMessage.value = "";
  try {
    await auth.login({
      identifier: identifier.value,
      password: password.value,
    });
    await router.push(auth.homePath);
  } catch (error) {
    errorMessage.value =
      error instanceof ApiError && error.status === 401
        ? "E-mail, telefone ou senha incorretos."
        : errorText(error, "Não foi possível entrar.");
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <main class="auth-page login-page auth-primary-page">
    <v-card class="login-card" elevation="8">
      <div class="login-brand">
        <v-icon
          icon="mdi-content-cut"
          class="login-scissors"
          aria-hidden="true"
        />
        <h1 :class="{ 'login-name--long': shop.name.length > 12 }">
          {{ shop.name }}
        </h1>
        <p>Acesse sua conta</p>
      </div>

      <v-card-text class="login-form-wrap">
        <v-alert
          v-if="errorMessage"
          type="error"
          variant="tonal"
          class="login-error"
        >
          {{ errorMessage }}
        </v-alert>

        <v-form @submit.prevent="submit">
          <v-text-field
            v-model="identifier"
            label="E-mail ou telefone"
            prepend-inner-icon="mdi-email"
            variant="outlined"
            autocomplete="username"
            class="login-field"
            required
          />

          <PasswordField
            v-model="password"
            label="Senha"
            prepend-inner-icon="mdi-lock"
            variant="outlined"
            autocomplete="current-password"
            class="login-field"
            required
          />

          <v-btn type="submit" block class="login-submit" :loading="loading">
            Entrar
          </v-btn>
        </v-form>

        <div class="login-links">
          <v-btn variant="text" class="forgot-link" to="/recuperar-senha">
            Esqueceu sua senha?
          </v-btn>
          <v-btn variant="text" class="register-link" to="/cadastro">
            Criar nova conta
          </v-btn>
        </div>
      </v-card-text>
    </v-card>
  </main>
</template>

<style scoped>
.login-page {
  display: grid;
  min-height: 100vh;
  min-height: 100dvh;
  place-items: center;
  padding: 24px 16px;
  background-color: var(--color-ink) !important;
  background-image:
    linear-gradient(
      135deg,
      var(--surface-ink-overlay),
      var(--surface-navy-overlay)
    ),
    url("https://images.unsplash.com/photo-1503951914875-452162b0f3f1?auto=format&fit=crop&w=1800&q=80");
  background-position: center;
  background-size: cover;
}

.login-card {
  width: min(100%, 400px);
  border: 1px solid var(--surface-steel-blue-border-soft) !important;
  border-radius: 18px !important;
  background: rgba(var(--color-navy-deep-rgb), 0.94) !important;
  box-shadow: var(--shadow-auth) !important;
}

.login-brand {
  padding: 32px 24px 8px;
  color: var(--color-paper);
  text-align: center;
}

.login-scissors {
  display: block;
  width: 48px;
  height: 48px;
  margin: 10px auto;
  color: var(--color-steel-blue);
  font-size: 28px;
}

.login-brand h1 {
  margin: 8px 0 0;
  color: var(--color-paper);
  font-family: "Manrope", sans-serif;
  font-size: clamp(1.7rem, 8vw, 2.2rem);
  font-weight: 700;
  letter-spacing: 0.06em;
  line-height: 1.15;
  overflow-wrap: anywhere;
  text-transform: uppercase;
}

.login-brand .login-name--long {
  font-size: clamp(1.25rem, 6vw, 1.5rem);
  letter-spacing: 0.03em;
}

.login-brand p {
  margin: 12px 0 0;
  color: var(--color-slate);
  font-family: "Manrope", sans-serif;
  font-size: 0.9rem;
}

.login-form-wrap {
  padding: 24px;
}

.login-field {
  margin-bottom: 16px;
}

.login-field :deep(.v-field) {
  min-height: 52px;
  border-radius: 8px;
  background: rgba(var(--color-ink-rgb), 0.24);
}

.login-field :deep(.v-field__input),
.login-field :deep(.v-label),
.login-field :deep(.v-field__prepend-inner),
.login-field :deep(.v-field__append-inner) {
  color: var(--color-paper);
}

.login-field :deep(.v-field__outline) {
  color: rgba(var(--color-slate-rgb), 0.5);
}

.login-field :deep(.v-field--focused) {
  box-shadow: 0 0 0 3px var(--surface-steel-blue-glow);
}

.login-submit {
  min-height: 48px;
  margin-top: 4px;
  border-radius: 8px !important;
  background: var(--color-action) !important;
  color: var(--color-paper) !important;
  font-family: "Manrope", sans-serif;
  font-weight: 600;
  text-transform: none;
  transition:
    transform 120ms ease,
    background-color 180ms ease;
}

.login-submit:hover {
  background: var(--color-action-hover) !important;
}

.login-submit:active {
  transform: scale(0.97);
}

.login-links {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px;
  margin-top: 18px;
}

.login-links .v-btn {
  min-height: 44px;
  padding-inline: 4px;
  font-family: "Manrope", sans-serif;
  font-size: 0.78rem;
  text-transform: none;
}

.forgot-link {
  color: var(--color-paper);
}

.register-link {
  color: var(--color-steel-blue);
}

.login-error {
  margin-bottom: 16px;
}

@media (max-width: 420px) {
  .login-page {
    padding-block: max(16px, env(safe-area-inset-top)) max(16px, env(safe-area-inset-bottom));
  }

  .login-form-wrap {
    padding: 16px 20px 20px;
  }

  .login-links {
    justify-content: center;
  }
}

/* Celular deitado: pouca altura, então a marca fica ao lado do formulário. */
@media (max-height: 480px) and (min-width: 560px) {
  .login-card {
    display: grid;
    width: min(100%, 720px);
    grid-template-columns: 2fr 3fr;
    align-items: center;
  }
}

@media (prefers-reduced-motion: reduce) {
  .login-submit {
    transition: none;
  }
}
</style>
