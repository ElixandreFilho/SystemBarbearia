<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { avatarUrl } from "../services/api";

/** Foto da pessoa ou, sem foto, a inicial do nome. Tamanho e cores vêm da classe de quem usa. */
const props = defineProps<{
  name: string;
  avatarId?: string | null;
  /** Endereço de uma foto ainda não enviada; tem preferência. */
  src?: string;
  /** Descrição do clique; com ela a foto vira um botão. */
  action?: string;
}>();
const failed = ref(false);
const url = computed(
  () => props.src || (props.avatarId ? avatarUrl(props.avatarId) : ""),
);
const initial = computed(() => props.name.trim().charAt(0).toUpperCase());

watch(
  url,
  () => {
    failed.value = false;
  },
);
</script>

<template>
  <component
    :is="action ? 'button' : 'span'"
    class="user-avatar"
    :type="action ? 'button' : undefined"
    :title="action"
    :aria-label="action"
    :aria-haspopup="action ? 'dialog' : undefined"
    :aria-hidden="action ? undefined : true"
  >
    <img
      v-if="url && !failed"
      :src="url"
      alt=""
      decoding="async"
      @error="failed = true"
    />
    <template v-else>{{ initial }}</template>
  </component>
</template>

<style scoped>
.user-avatar {
  position: relative;
  flex: none;
}

button.user-avatar {
  cursor: zoom-in;
}

/* Área de toque maior que o círculo. */
button.user-avatar::after {
  position: absolute;
  inset: -6px;
  border-radius: 50%;
  content: "";
}

button.user-avatar:hover {
  filter: brightness(1.12);
}

button.user-avatar:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.user-avatar img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  border-radius: inherit;
  object-fit: cover;
}
</style>
