<script setup lang="ts">
import { ref } from "vue";

import { useAutoDismiss } from "../composables/useAutoDismiss";
import AppToast from "./AppToast.vue";
import ProfileForm from "./ProfileForm.vue";

const open = defineModel<boolean>({ required: true });
const errorMessage = ref("");
const successMessage = ref("");
useAutoDismiss([errorMessage, successMessage]);

function showSuccess(message: string) {
  errorMessage.value = "";
  successMessage.value = message;
}
</script>

<template>
  <v-dialog v-model="open" max-width="480" scrollable aria-label="Meu perfil">
    <v-card>
      <v-card-title class="dialog-title-row">
        <span>Meu perfil</span>
        <v-btn
          icon="mdi-close"
          variant="text"
          aria-label="Fechar"
          @click="open = false"
        />
      </v-card-title>
      <v-card-text>
        <ProfileForm
          variant="filled"
          @saved="
            showSuccess($event);
            open = false;
          "
          @photo-saved="showSuccess"
          @failed="errorMessage = $event"
        />
      </v-card-text>
    </v-card>
  </v-dialog>
  <AppToast
    :error="errorMessage"
    :success="successMessage"
    @dismiss="errorMessage = successMessage = ''"
  />
</template>
