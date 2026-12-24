<script setup lang="ts">
import UserAvatar from "./UserAvatar.vue";
import WhatsAppLink from "./WhatsAppLink.vue";

export interface Person {
  id: string;
  full_name: string;
  avatar_id: string | null;
  /** Ausentes enquanto carregam; nulos quando a pessoa não cadastrou. */
  email?: string | null;
  phone?: string | null;
}

/** Foto ampliada e contato, para reconhecer a pessoa. */
defineProps<{ person: Person | null }>();
const emit = defineEmits<{ close: [] }>();
</script>

<template>
  <v-dialog
    :model-value="Boolean(person)"
    max-width="340"
    :aria-label="person ? `Perfil de ${person.full_name}` : undefined"
    @update:model-value="(open: boolean) => !open && emit('close')"
  >
    <v-card v-if="person" class="person-card">
      <v-btn
        class="person-close"
        icon="mdi-close"
        variant="text"
        aria-label="Fechar"
        @click="emit('close')"
      />
      <v-card-text class="person-content">
        <UserAvatar
          class="person-photo"
          :name="person.full_name"
          :avatar-id="person.avatar_id"
        />
        <h2>{{ person.full_name }}</h2>
        <p v-if="person.email === undefined">Carregando contato…</p>
        <template v-else>
          <WhatsAppLink
            class="person-phone"
            :phone="person.phone"
            :name="person.full_name"
          />
          <WhatsAppLink retry :phone="person.phone" :name="person.full_name" />
          <a v-if="person.email" :href="`mailto:${person.email}`"
            ><v-icon icon="mdi-email-outline" size="18" />{{ person.email }}</a
          >
        </template>
      </v-card-text>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.person-close {
  position: absolute;
  z-index: 1;
  top: 8px;
  right: 8px;
  color: var(--text-soft);
}

.person-content {
  display: grid;
  justify-items: center;
  gap: 4px;
  padding: 36px 20px 24px !important;
  text-align: center;
}

/* A altura também limita a foto, para caber com o celular deitado. */
.person-photo {
  display: grid;
  width: min(220px, 50vh);
  height: min(220px, 50vh);
  place-items: center;
  border: 3px solid rgba(var(--color-steel-blue-rgb), 0.8);
  border-radius: 50%;
  background: var(--color-action);
  color: var(--on-action);
  font-size: 5rem;
  font-weight: 700;
}

.person-content h2 {
  margin: 14px 0 4px;
  color: var(--color-paper);
  font-size: 1.2rem;
  line-height: 1.3;
  overflow-wrap: anywhere;
}

.person-content .person-phone {
  color: var(--text-success);
  font-size: 1rem;
}

.person-content a {
  display: inline-flex;
  min-height: 44px;
  align-items: center;
  gap: 8px;
  color: var(--text-accent-strong);
  overflow-wrap: anywhere;
}
</style>
