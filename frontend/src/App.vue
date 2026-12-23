<script setup lang="ts">
import { computed, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { useAuthStore } from "./stores/auth";

const auth = useAuthStore();
const route = useRoute();
const router = useRouter();
const userInitial = computed(
  () => auth.user?.full_name?.trim().charAt(0).toUpperCase() || "B",
);

// Sessão encerrada pelo servidor: volta ao login em vez de deixar a tela quebrada.
watch(
  () => auth.user,
  (user) => {
    if (!user && route.meta.requiresAuth) router.push("/login");
  },
);
</script>

<template>
  <v-app>
    <v-app-bar v-if="auth.user" class="global-app-bar">
      <v-app-bar-title class="global-brand"
        ><span class="global-brand-mark" aria-hidden="true"
          ><v-icon icon="mdi-content-cut" size="17" /></span
        ><span>Barber<span>Shop</span></span></v-app-bar-title
      >
      <div class="global-user" :title="auth.user.full_name">
        <span class="global-user-name">{{ auth.user.full_name }}</span>
        <span class="global-user-avatar" aria-hidden="true">{{
          userInitial
        }}</span>
      </div>
    </v-app-bar>
    <v-main><router-view /></v-main>
  </v-app>
</template>
