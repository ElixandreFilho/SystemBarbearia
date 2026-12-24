<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { useShopStore } from "../stores/shop";
import { useWhatsappStore } from "../stores/whatsapp";
import { temporaryPasswordMessage } from "../utils/messages";
import WhatsAppLink from "./WhatsAppLink.vue";

export interface TemporaryAccess {
  full_name: string;
  phone: string | null;
  password: string;
}

/** Mostrada uma única vez: depois de fechar, só gerando outra. */
const props = defineProps<{ access: TemporaryAccess | null }>();
const emit = defineEmits<{ close: [] }>();

const shop = useShopStore();
const whatsapp = useWhatsappStore();
const passwordRef = ref<HTMLElement | null>(null);
const copyState = ref<"idle" | "copied" | "manual">("idle");
const message = computed(() =>
  props.access
    ? temporaryPasswordMessage(
        props.access.full_name,
        props.access.password,
        shop.name,
      )
    : "",
);
const url = computed(() => whatsapp.url(props.access?.phone, message.value));

watch(
  () => props.access,
  () => {
    copyState.value = "idle";
  },
);

async function copy() {
  try {
    await navigator.clipboard.writeText(props.access?.password ?? "");
    copyState.value = "copied";
  } catch {
    // Fora de HTTPS o navegador não oferece a cópia direta: seleciona e tenta o modo antigo.
    if (passwordRef.value) getSelection()?.selectAllChildren(passwordRef.value);
    copyState.value = document.execCommand("copy") ? "copied" : "manual";
  }
}
</script>

<template>
  <v-dialog
    :model-value="Boolean(access)"
    max-width="420"
    persistent
    aria-label="Senha provisória"
  >
    <v-card v-if="access" class="confirmation-dialog temporary-password">
      <v-card-title class="dialog-title-row"
        ><span>Senha provisória</span
        ><v-btn
          icon="mdi-close"
          variant="text"
          aria-label="Fechar"
          @click="emit('close')"
      /></v-card-title>
      <v-card-text>
        <p>Envie para {{ access.full_name }}:</p>
        <strong ref="passwordRef" class="temporary-password-value">{{
          access.password
        }}</strong>
        <p class="temporary-password-note">
          Vale por 24 horas e só serve para o cliente criar a própria senha. Ela
          não aparece de novo depois de fechar.
        </p>
        <p v-if="!url" class="temporary-password-note">
          O telefone deste cliente está incompleto, por isso não há botão do
          WhatsApp.
        </p>
        <p class="temporary-password-note" role="status">
          {{
            copyState === "manual"
              ? "Não foi possível copiar. Selecione a senha e copie."
              : ""
          }}
        </p>
      </v-card-text>
      <v-card-actions class="temporary-password-actions">
        <v-btn
          v-if="url"
          class="complete-button"
          prepend-icon="mdi-whatsapp"
          :href="url"
          target="_blank"
          rel="noopener noreferrer"
          >Enviar pelo WhatsApp</v-btn
        >
        <WhatsAppLink
          class="temporary-password-retry"
          retry
          :phone="access.phone"
          :name="access.full_name"
          :message="message"
        />
        <v-btn
          class="secondary-button"
          :prepend-icon="
            copyState === 'copied' ? 'mdi-check' : 'mdi-content-copy'
          "
          @click="copy"
          >{{ copyState === "copied" ? "Copiada" : "Copiar senha" }}</v-btn
        >
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.temporary-password-value {
  display: block;
  margin: 12px 0;
  padding: 14px;
  border: 1px dashed rgba(var(--color-steel-blue-rgb), 0.6);
  border-radius: 10px;
  background: var(--item-solid);
  color: var(--color-paper);
  font-size: 1.5rem;
  letter-spacing: 0.04em;
  text-align: center;
  user-select: all;
}

.temporary-password-note {
  margin: 6px 0 0;
  color: var(--text-muted);
  font-size: 0.82rem;
}

.temporary-password-actions {
  display: grid !important;
  grid-template-columns: 1fr !important;
  gap: 8px;
}

.temporary-password-retry {
  justify-self: center;
}

.temporary-password-actions .v-btn {
  width: 100%;
  margin: 0 !important;
}
</style>
