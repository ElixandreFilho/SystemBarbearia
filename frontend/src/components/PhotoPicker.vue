<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";

import { preparePhoto } from "../utils/photo";
import UserAvatar from "./UserAvatar.vue";

/** Escolha de foto. Quem usa decide se envia na hora ou só ao salvar o formulário. */
const props = defineProps<{
  name: string;
  avatarId?: string | null;
  /** Ainda não enviada: um arquivo novo, ou nulo para remover a atual. */
  modelValue?: Blob | null;
  /** O que está na foto: "foto de perfil", "foto da barbearia". */
  label: string;
  loading?: boolean;
  /** Descrição do clique na foto; com ela a foto vira um botão. */
  action?: string;
}>();
const emit = defineEmits<{
  "update:modelValue": [photo: Blob | null | undefined];
  failed: [message: string];
  open: [];
}>();

const input = ref<HTMLInputElement | null>(null);
const preview = ref("");
const preparing = ref(false);
const savedId = computed(() =>
  props.modelValue === null ? null : props.avatarId,
);
const hasPhoto = computed(() => Boolean(preview.value || savedId.value));

function releasePreview() {
  if (preview.value) URL.revokeObjectURL(preview.value);
}
watch(
  () => props.modelValue,
  (photo) => {
    releasePreview();
    preview.value = photo ? URL.createObjectURL(photo) : "";
  },
  { immediate: true },
);
onBeforeUnmount(releasePreview);

async function choose(event: Event) {
  const field = event.target as HTMLInputElement;
  const file = field.files?.[0];
  // Limpa o campo para que a mesma foto possa ser escolhida de novo.
  field.value = "";
  if (!file) return;
  preparing.value = true;
  const photo = await preparePhoto(file).catch(() => null);
  preparing.value = false;
  if (photo) emit("update:modelValue", photo);
  else
    emit(
      "failed",
      "Não foi possível abrir esta imagem. Use uma foto em JPG, PNG ou WebP.",
    );
}

function remove() {
  // Sem foto salva, remover é só desistir da escolha.
  emit("update:modelValue", props.avatarId ? null : undefined);
}
</script>

<template>
  <div class="photo-picker">
    <UserAvatar
      class="photo-picker-image"
      :name="name || '?'"
      :avatar-id="savedId"
      :src="preview"
      :action="hasPhoto ? action : undefined"
      @click="action && hasPhoto && emit('open')"
    />
    <div class="photo-picker-actions">
      <v-btn
        class="secondary-button"
        prepend-icon="mdi-camera-outline"
        :loading="loading || preparing"
        @click="input?.click()"
        >{{ hasPhoto ? "Trocar foto" : "Colocar foto" }}</v-btn
      >
      <v-btn
        v-if="hasPhoto"
        class="danger-outline-button"
        :disabled="loading || preparing"
        @click="remove"
        >Remover</v-btn
      >
      <small v-else>A foto é opcional.</small>
    </div>
    <input
      ref="input"
      class="photo-picker-input"
      type="file"
      accept="image/*"
      tabindex="-1"
      :aria-label="`Escolher ${label}`"
      @change="choose"
    />
  </div>
</template>

<style scoped>
.photo-picker {
  display: flex;
  align-items: center;
  gap: 16px;
}

.photo-picker-image {
  display: grid;
  width: 84px;
  height: 84px;
  place-items: center;
  border: 2px solid rgba(var(--color-steel-blue-rgb), 0.8);
  border-radius: 50%;
  background: var(--color-action);
  color: var(--on-action);
  font-size: 2rem;
  font-weight: 700;
}

.photo-picker-actions {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
  color: var(--text-soft);
}

.photo-picker-input {
  display: none;
}
</style>
