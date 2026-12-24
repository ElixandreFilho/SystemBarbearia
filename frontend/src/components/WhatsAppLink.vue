<script setup lang="ts">
import { computed } from "vue";

import { formatPhone, whatsappUrl } from "../utils/phone";

/** Telefone que abre a conversa no WhatsApp. Número incompleto aparece só como texto. */
const props = defineProps<{ phone: string | null | undefined; name: string }>();
const url = computed(() => whatsappUrl(props.phone));
</script>

<template>
  <a
    v-if="url"
    class="whatsapp-link"
    :href="url"
    target="_blank"
    rel="noopener noreferrer"
    :aria-label="`Abrir WhatsApp de ${name}: ${formatPhone(phone)}`"
    @click.stop
    ><v-icon icon="mdi-whatsapp" size="17" aria-hidden="true" />{{
      formatPhone(phone)
    }}</a
  >
  <span v-else-if="phone">{{ phone }}</span>
</template>

<style scoped>
.whatsapp-link {
  display: inline-flex;
  width: fit-content;
  min-height: 32px;
  align-items: center;
  gap: 6px;
  color: var(--text-success);
  font-size: 0.8rem;
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
}

.whatsapp-link:hover {
  text-decoration: underline;
}

.whatsapp-link:focus-visible {
  border-radius: 6px;
  outline: none;
  box-shadow: var(--focus-ring);
}
</style>
