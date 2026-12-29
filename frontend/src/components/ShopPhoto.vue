<script setup lang="ts">
import { ref } from "vue";

import { useShopStore } from "../stores/shop";
import PersonDialog from "./PersonDialog.vue";
import UserAvatar from "./UserAvatar.vue";

/** Foto da barbearia para os clientes; o toque amplia. Sem foto, não ocupa espaço. */
const shop = useShopStore();
const open = ref(false);
</script>

<template>
  <UserAvatar
    v-if="shop.avatarId"
    class="shop-photo"
    :name="shop.name"
    :avatar-id="shop.avatarId"
    :action="`Ampliar foto de ${shop.name}`"
    @click="open = true"
  />
  <PersonDialog
    :person="
      open
        ? {
            id: shop.name,
            full_name: shop.name,
            avatar_id: shop.avatarId,
            email: null,
            phone: null,
          }
        : null
    "
    @close="open = false"
  />
</template>

<style scoped>
.shop-photo {
  width: 64px;
  height: 64px;
  border: 2px solid rgba(var(--color-steel-blue-rgb), 0.8);
  border-radius: 50%;
  background: var(--color-action);
  color: var(--on-action);
}
</style>
