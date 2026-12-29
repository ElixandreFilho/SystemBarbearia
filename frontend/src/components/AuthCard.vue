<script setup lang="ts">
import { useShopStore } from "../stores/shop";
import ThemeToggle from "./ThemeToggle.vue";
import UserAvatar from "./UserAvatar.vue";

/** Moldura única de entrar, criar conta e recuperar senha. */
withDefaults(
  defineProps<{
    title: string;
    subtitle: string;
    icon?: string;
    /** Padrão: o nome da barbearia. */
    brand?: string;
    error?: string;
    success?: string;
  }>(),
  { icon: "mdi-content-cut", brand: "", error: "", success: "" },
);
const shop = useShopStore();
</script>

<template>
  <main class="auth-page">
    <section class="auth-card">
      <ThemeToggle class="auth-theme" />
      <header class="auth-brand">
        <UserAvatar
          v-if="!brand && !shop.missing && shop.avatarId"
          class="auth-icon auth-photo"
          :name="shop.name"
          :avatar-id="shop.avatarId"
        />
        <span v-else class="auth-icon" aria-hidden="true"
          ><v-icon :icon="icon"
        /></span>
        <p class="auth-shop">{{ brand || shop.name }}</p>
        <h1>{{ title }}</h1>
        <p>{{ subtitle }}</p>
      </header>
      <div class="auth-body">
        <v-alert v-if="error" type="error" variant="tonal">{{ error }}</v-alert>
        <v-alert v-if="success" type="success" variant="tonal">{{
          success
        }}</v-alert>
        <slot />
        <nav class="auth-links" aria-label="Outras opções">
          <slot name="links" />
        </nav>
      </div>
    </section>
  </main>
</template>

<style scoped>
.auth-page {
  display: grid;
  min-width: 0;
  min-height: 100dvh;
  place-items: center;
  padding: max(24px, env(safe-area-inset-top))
    max(16px, env(safe-area-inset-right)) max(24px, env(safe-area-inset-bottom))
    max(16px, env(safe-area-inset-left));
  background-color: var(--page-bg);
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
.auth-theme {
  position: absolute;
  top: 12px;
  right: 12px;
}
/* Mesma superfície dos formulários do painel. */
.auth-card {
  position: relative;
  width: min(100%, 420px);
  min-width: 0;
  padding: 28px 24px;
  border: 1px solid var(--card-form-line);
  border-radius: 12px;
  background: var(--card-form-bg);
  box-shadow: var(--shadow-auth);
  color: var(--color-paper);
}
.auth-brand {
  margin-bottom: 22px;
  text-align: center;
}
.auth-icon {
  display: grid;
  width: 48px;
  height: 48px;
  margin: 0 auto 12px;
  place-items: center;
  border-radius: 10px;
  background: var(--color-action);
  color: var(--on-action);
}
.auth-photo {
  width: 76px;
  height: 76px;
  border: 2px solid rgba(var(--color-steel-blue-rgb), 0.8);
  border-radius: 50%;
}
.auth-brand h1 {
  margin: 6px 0 0;
  font-family: var(--font-ui);
  font-size: 1.5rem;
  font-weight: 700;
  line-height: 1.25;
}
.auth-brand p {
  margin: 6px 0 0;
  color: var(--text-muted);
  font-size: 0.88rem;
}
.auth-brand .auth-shop {
  margin: 0;
  color: var(--text-accent);
  font-size: 0.95rem;
  font-weight: 600;
  overflow-wrap: anywhere;
}
.auth-body :deep(.v-alert) {
  margin-bottom: 18px;
  border-radius: var(--radius-control);
}
.auth-body :deep(.v-alert.text-error) {
  color: var(--text-danger) !important;
}
.auth-body :deep(.v-input) {
  margin-bottom: 14px;
}
.auth-body :deep(.v-field) {
  border-radius: 8px;
  background: rgba(var(--color-ink-rgb), 0.34);
  color: var(--color-paper);
}
.auth-body :deep(.v-field__outline) {
  color: rgba(var(--color-slate-rgb), 0.6);
}
.auth-body :deep(.v-field-label.v-label) {
  color: var(--text-soft);
  opacity: 1;
}
.auth-body :deep(.v-field__prepend-inner .v-icon),
.auth-body :deep(.v-field__append-inner .v-icon) {
  color: var(--text-muted);
  opacity: 1;
}
.auth-links {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 0 20px;
  margin-top: 14px;
}
.auth-links :slotted(a) {
  display: inline-flex;
  min-height: 44px;
  align-items: center;
  color: var(--text-accent);
  font-size: 0.85rem;
  text-decoration: none;
}
.auth-links :slotted(a:hover) {
  text-decoration: underline;
}
@media (max-width: 480px) {
  .auth-card {
    padding: 24px 18px;
  }
}
/* Celular deitado: pouca altura, então a marca fica ao lado do formulário. */
@media (max-height: 480px) and (min-width: 560px) {
  .auth-card {
    display: grid;
    width: min(100%, 720px);
    grid-template-columns: 2fr 3fr;
    align-items: center;
    gap: 24px;
  }
  .auth-brand {
    margin: 0;
  }
}
</style>
