<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";

import { apiRequest } from "../services/api";
import { useAuthStore } from "../stores/auth";
import { errorText, formatDate } from "../utils/format";
import {
  bookingMessage,
  DEFAULT_MESSAGES,
  MESSAGE_FIELDS,
  type MessageKind,
} from "../utils/messages";

export interface MessageTexts {
  reminder_message: string | null;
  cancellation_message: string | null;
}

/** Textos que o barbeiro envia aos clientes. O padrão é guardado como vazio. */
const props = defineProps<{ texts: MessageTexts | null; shop: string }>();
const emit = defineEmits<{ saved: [texts: MessageTexts]; failed: [message: string] }>();

const auth = useAuthStore();
const kind = ref<MessageKind>("reminder");
const form = ref({ ...DEFAULT_MESSAGES });
const saving = ref(false);
const area = ref<HTMLElement | null>(null);
const sample = {
  customer_name: "João Silva",
  date: formatDate(new Date()),
  start_time: "15:00",
  service_names: ["Corte", "Barba"],
};
const preview = computed(() =>
  bookingMessage(kind.value, form.value[kind.value], sample, props.shop),
);

watch(
  () => props.texts,
  (texts) => {
    form.value = {
      reminder: texts?.reminder_message ?? DEFAULT_MESSAGES.reminder,
      cancellation: texts?.cancellation_message ?? DEFAULT_MESSAGES.cancellation,
    };
  },
  { immediate: true },
);

/** Põe o campo onde o cursor estava. */
async function insert(field: string) {
  const input = area.value?.querySelector("textarea");
  const text = form.value[kind.value];
  const start = input?.selectionStart ?? text.length;
  const end = input?.selectionEnd ?? start;
  const next = text.slice(0, start) + field + text.slice(end);
  if (next.length > 600) return;
  form.value[kind.value] = next;
  await nextTick();
  input?.focus();
  input?.setSelectionRange(start + field.length, start + field.length);
}

const toSave = (name: MessageKind) => {
  const text = form.value[name].trim();
  return text && text !== DEFAULT_MESSAGES[name] ? text : null;
};

async function save() {
  saving.value = true;
  try {
    const saved = await apiRequest<MessageTexts>(
      "/admin/settings",
      {
        method: "PATCH",
        body: JSON.stringify({
          reminder_message: toSave("reminder"),
          cancellation_message: toSave("cancellation"),
        }),
      },
      auth.accessToken ?? undefined,
    );
    emit("saved", saved);
  } catch (error) {
    emit("failed", errorText(error, "Não foi possível salvar as mensagens."));
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <section class="panel panel--form">
    <header class="panel-heading">
      <span class="panel-icon"><v-icon icon="mdi-whatsapp" /></span>
      <div>
        <h2>Mensagens do WhatsApp</h2>
        <p>Textos prontos que você envia aos clientes</p>
      </div>
    </header>
    <div class="segmented message-kind" role="group" aria-label="Mensagem">
      <button
        type="button"
        :aria-pressed="kind === 'reminder'"
        @click="kind = 'reminder'"
      >
        Lembrete
      </button>
      <button
        type="button"
        :aria-pressed="kind === 'cancellation'"
        @click="kind = 'cancellation'"
      >
        Cancelamento
      </button>
    </div>
    <div class="message-grid">
      <div ref="area" class="panel-fields">
        <v-textarea
          v-model="form[kind]"
          label="Texto da mensagem"
          variant="outlined"
          rows="5"
          auto-grow
          maxlength="600"
          counter="600"
        />
        <p class="panel-hint">
          Toque para incluir um dado, preenchido sozinho em cada mensagem:
        </p>
        <div class="message-fields">
          <button
            v-for="field in MESSAGE_FIELDS"
            :key="field"
            type="button"
            :aria-label="`Incluir ${field}`"
            @click="insert(`{${field}}`)"
          >
            {{ field }}
          </button>
        </div>
      </div>
      <div>
        <h3 class="panel-subtitle message-preview-title">
          Como o cliente recebe
        </h3>
        <p class="message-preview">{{ preview }}</p>
      </div>
    </div>
    <div class="message-actions">
      <v-btn
        class="secondary-button"
        :disabled="form[kind] === DEFAULT_MESSAGES[kind]"
        @click="form[kind] = DEFAULT_MESSAGES[kind]"
        >Voltar ao texto original</v-btn
      >
      <v-btn class="save-button" :loading="saving" @click="save"
        >Salvar mensagens</v-btn
      >
    </div>
  </section>
</template>

<style scoped>
.message-kind {
  margin-bottom: 18px;
}

.panel-hint {
  margin: 0;
  color: var(--panel-muted);
  font-size: 0.8rem;
}

.message-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr));
  gap: 20px;
}

.message-fields {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.message-fields button {
  min-height: 44px;
  padding: 0 14px;
  border: 1px solid rgba(var(--color-steel-blue-rgb), 0.6);
  border-radius: 22px;
  background: var(--item-solid);
  color: var(--color-paper);
  font-size: 0.84rem;
}

.message-fields button:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.panel .message-preview-title {
  margin-top: 0;
}

.message-preview {
  margin: 0;
  padding: 14px;
  border: 1px solid var(--panel-line);
  border-radius: 10px;
  background: var(--item-solid);
  color: var(--color-paper);
  font-size: 0.88rem;
  line-height: 1.5;
  overflow-wrap: anywhere;
  white-space: pre-line;
}

.message-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 20px;
}

.message-actions .v-btn {
  flex: 1 1 200px;
}
</style>
