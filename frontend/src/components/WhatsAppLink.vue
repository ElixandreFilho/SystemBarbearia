<script setup lang="ts">
import { computed } from "vue";

import { useWhatsappStore } from "../stores/whatsapp";
import { formatPhone } from "../utils/phone";

/** Telefone que abre a conversa no WhatsApp. Número incompleto aparece só como texto. */
const props = defineProps<{
  phone: string | null | undefined;
  name: string;
  message?: string;
  /** Segunda tentativa, com ou sem o nono dígito; ao usar, vira o número padrão do cliente. */
  retry?: boolean;
}>();
const whatsapp = useWhatsappStore();
const url = computed(() =>
  whatsapp.url(props.phone, props.message, props.retry),
);
const label = computed(() => {
  if (!props.retry) return formatPhone(props.phone);
  const other = whatsapp.isWithoutNinth(props.phone ?? "") ? "com" : "sem";
  return `Não abriu? Tentar ${other} o 9`;
});

function opened() {
  if (props.retry && props.phone) void whatsapp.swap(props.phone);
}
</script>

<template>
  <a
    v-if="url"
    class="whatsapp-link"
    :class="{ 'whatsapp-link--retry': retry }"
    :href="url"
    target="_blank"
    rel="noopener noreferrer"
    :aria-label="
      retry
        ? `${label} no WhatsApp de ${name}`
        : `Abrir WhatsApp de ${name}: ${label}`
    "
    @click.stop="opened"
    ><v-icon v-if="!retry" icon="mdi-whatsapp" size="17" aria-hidden="true" />{{
      label
    }}</a
  >
  <span v-else-if="phone && !retry">{{ phone }}</span>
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

.whatsapp-link--retry {
  min-height: 40px;
  color: var(--text-muted);
  text-decoration: underline;
  text-underline-offset: 3px;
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
