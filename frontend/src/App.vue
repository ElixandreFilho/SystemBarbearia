<script setup lang="ts">
import { ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import AuthCard from "./components/AuthCard.vue";
import ProfileDialog from "./components/ProfileDialog.vue";
import ThemeToggle from "./components/ThemeToggle.vue";
import UserAvatar from "./components/UserAvatar.vue";
import { useAuthStore } from "./stores/auth";
import { useShopStore } from "./stores/shop";
import { useThemeStore } from "./stores/theme";

const auth = useAuthStore();
const route = useRoute();
const router = useRouter();
const shop = useShopStore();
useThemeStore();
const profileOpen = ref(false);

// Ao voltar para a aba, busca de novo: o administrador pode ter mudado o nome.
void shop.load();
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") void shop.load();
});
watch(
  () => shop.name,
  (name) => {
    document.title = name;
  },
  { immediate: true },
);

// Sessão encerrada pelo servidor: volta ao login em vez de deixar a tela quebrada.
watch(
  () => auth.user,
  (user) => {
    if (!user) profileOpen.value = false;
    if (!user && route.meta.requiresAuth) router.push("/login");
  },
);
</script>

<template>
  <v-app>
    <v-app-bar
      v-if="!shop.missing && (auth.user || route.path === '/')"
      class="global-app-bar"
    >
      <v-app-bar-title class="global-brand"
        ><span class="global-brand-mark" aria-hidden="true"
          ><v-icon icon="mdi-content-cut" size="17" /></span
        ><span class="global-brand-name">{{ shop.name }}</span></v-app-bar-title
      >
      <div class="global-actions">
        <ThemeToggle />
        <v-btn v-if="!auth.user" class="global-login" to="/login">Entrar</v-btn>
        <button
          v-else
          class="global-user"
          type="button"
          title="Meu perfil"
          aria-haspopup="dialog"
          :aria-label="`Abrir meu perfil: ${auth.user.full_name}`"
          @click="profileOpen = true"
        >
          <span class="global-user-name">{{ auth.user.full_name }}</span>
          <UserAvatar
            class="global-user-avatar"
            :name="auth.user.full_name"
            :avatar-id="auth.user.avatar_id"
          />
        </button>
      </div>
    </v-app-bar>
    <ProfileDialog v-if="auth.user" v-model="profileOpen" />
    <v-main>
      <AuthCard
        v-if="shop.missing"
        icon="mdi-store-search-outline"
        title="Barbearia não encontrada"
        subtitle="Confira o link que a sua barbearia enviou"
      />
      <router-view v-else />
    </v-main>
  </v-app>
</template>
