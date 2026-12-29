<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { apiRequest, sendPhoto } from "../services/api";
import { useAuthStore } from "../stores/auth";
import type { User } from "../types/auth";
import { errorText } from "../utils/format";
import { formatPhone, phoneDigits } from "../utils/phone";
import PersonDialog from "./PersonDialog.vue";
import PasswordField from "./PasswordField.vue";
import PhotoPicker from "./PhotoPicker.vue";

defineProps<{ variant: "outlined" | "filled" }>();
const emit = defineEmits<{
  saved: [message: string];
  photoSaved: [message: string];
  failed: [message: string];
}>();

const auth = useAuthStore();
const isCustomer = computed(() => auth.user?.role === "CUSTOMER");
const saving = ref(false);
const savingPhoto = ref(false);
const photoOpen = ref(false);
const form = ref(currentData());
const contactChanged = computed(
  () =>
    form.value.email.trim() !== (auth.user?.email ?? "") ||
    phoneDigits(form.value.phone) !== phoneDigits(auth.user?.phone ?? "") ||
    form.value.username.trim().toLowerCase() !== (auth.user?.username ?? ""),
);

function currentData() {
  return {
    full_name: auth.user?.full_name ?? "",
    email: auth.user?.email ?? "",
    phone: formatPhone(auth.user?.phone),
    username: auth.user?.username ?? "",
    password: "",
    current_password: "",
  };
}

// Compara os dados, não o objeto: a renovação da sessão troca o objeto e apagaria o que foi digitado.
watch(
  () =>
    JSON.stringify([
      auth.user?.full_name,
      auth.user?.email,
      auth.user?.phone,
      auth.user?.username,
    ]),
  () => {
    form.value = currentData();
  },
);

async function save() {
  if (
    (contactChanged.value || form.value.password) &&
    !form.value.current_password
  ) {
    emit(
      "failed",
      "Informe sua senha atual para trocar usuário, telefone, e-mail ou senha.",
    );
    return;
  }
  saving.value = true;
  try {
    const payload: Record<string, string | null> = {
      full_name: form.value.full_name.trim(),
      email: form.value.email.trim() || null,
      phone: form.value.phone.trim() || null,
      username: form.value.username.trim() || null,
    };
    if (form.value.password) payload.password = form.value.password;
    if (form.value.current_password)
      payload.current_password = form.value.current_password;
    auth.user = await apiRequest<User>(
      "/auth/me",
      { method: "PATCH", body: JSON.stringify(payload) },
      auth.accessToken ?? undefined,
    );
    form.value = currentData();
    emit("saved", "Perfil atualizado.");
  } catch (error) {
    emit("failed", errorText(error, "Não foi possível atualizar o perfil."));
  } finally {
    saving.value = false;
  }
}

async function savePhoto(photo: Blob | null | undefined) {
  if (photo === undefined) return;
  savingPhoto.value = true;
  try {
    auth.user = await sendPhoto<User>(
      "/auth/me/avatar",
      photo,
      auth.accessToken ?? undefined,
    );
    emit("photoSaved", photo ? "Foto atualizada." : "Foto removida.");
  } catch (error) {
    emit("failed", errorText(error, "Não foi possível salvar a foto."));
  } finally {
    savingPhoto.value = false;
  }
}
</script>

<template>
  <form v-if="auth.user" class="profile-form" @submit.prevent="save">
    <PhotoPicker
      :name="auth.user.full_name"
      :avatar-id="auth.user.avatar_id"
      label="foto de perfil"
      action="Ampliar minha foto"
      :loading="savingPhoto"
      @update:model-value="savePhoto"
      @failed="emit('failed', $event)"
      @open="photoOpen = true"
    />
    <v-text-field
      v-model="form.full_name"
      label="Nome completo"
      autocomplete="name"
      maxlength="120"
      :variant="variant"
    />
    <v-text-field
      v-model="form.phone"
      :label="isCustomer ? 'Telefone com DDD' : 'Telefone'"
      type="tel"
      autocomplete="tel"
      maxlength="30"
      :variant="variant"
      @blur="form.phone = formatPhone(form.phone)"
    />
    <v-text-field
      v-model="form.username"
      label="Nome de usuário (opcional)"
      autocomplete="off"
      autocapitalize="none"
      spellcheck="false"
      maxlength="30"
      hint="Serve para entrar, como joao.silva"
      persistent-hint
      :variant="variant"
    />
    <v-text-field
      v-model="form.email"
      :label="isCustomer ? 'E-mail (opcional)' : 'E-mail'"
      type="email"
      autocomplete="email"
      :variant="variant"
    />
    <PasswordField
      v-model="form.password"
      label="Nova senha (opcional)"
      autocomplete="new-password"
      hint="Deixe em branco para manter a senha atual."
      persistent-hint
      :variant="variant"
    />
    <PasswordField
      v-model="form.current_password"
      label="Senha atual"
      autocomplete="current-password"
      hint="Necessária para trocar usuário, telefone, e-mail ou senha."
      persistent-hint
      :variant="variant"
    />
    <v-btn class="save-button" type="submit" block :loading="saving"
      >Salvar meu perfil</v-btn
    >
    <PersonDialog
      :person="photoOpen ? auth.user : null"
      @close="photoOpen = false"
    />
  </form>
</template>

<style scoped>
.profile-form {
  display: grid;
  gap: 14px;
}
</style>
