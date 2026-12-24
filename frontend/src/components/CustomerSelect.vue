<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";

import { apiRequest } from "../services/api";
import { useAuthStore } from "../stores/auth";
import { formatPhone } from "../utils/phone";

interface CustomerOption {
  id: string;
  full_name: string;
  email?: string | null;
  phone?: string | null;
}

/** `selected` garante o nome na tela mesmo quando o cliente não veio na busca. */
const props = defineProps<{ selected?: CustomerOption | null }>();
const model = defineModel<string>({ required: true });

const auth = useAuthStore();
const results = ref<CustomerOption[]>([]);
const chosen = ref<CustomerOption | null>(null);
const loading = ref(false);
let timer: ReturnType<typeof setTimeout> | undefined;
let requestId = 0;

const options = computed(() => {
  const pinned = [chosen.value, props.selected].find(
    (item) => item?.id === model.value,
  );
  return pinned && !results.value.some((item) => item.id === pinned.id)
    ? [pinned, ...results.value]
    : results.value;
});

async function search(term: string) {
  const current = ++requestId;
  loading.value = true;
  try {
    const query = new URLSearchParams({ limit: "20", is_active: "true" });
    if (term.trim()) query.set("search", term.trim());
    const found = await apiRequest<CustomerOption[]>(
      `/admin/customers?${query}`,
      {},
      auth.accessToken ?? undefined,
    );
    if (current === requestId) results.value = found;
  } catch {
    if (current === requestId) results.value = [];
  } finally {
    if (current === requestId) loading.value = false;
  }
}

function onSearch(term: string) {
  clearTimeout(timer);
  // Ao escolher, o campo passa a conter o próprio nome: não é uma busca nova.
  if (options.value.some((item) => item.id === model.value && item.full_name === term)) return;
  timer = setTimeout(() => search(term), 300);
}

function onSelect(id: string | null) {
  chosen.value = options.value.find((item) => item.id === id) ?? null;
  model.value = id ?? "";
}

onMounted(() => search(""));
onBeforeUnmount(() => clearTimeout(timer));
</script>

<template>
  <v-autocomplete
    :model-value="model || null"
    label="Cliente"
    placeholder="Nome, e-mail ou telefone"
    prepend-inner-icon="mdi-account-outline"
    :items="options"
    item-title="full_name"
    item-value="id"
    :loading="loading"
    no-filter
    no-data-text="Nenhum cliente ativo encontrado."
    variant="outlined"
    @update:model-value="onSelect"
    @update:search="onSearch"
  >
    <template #item="{ props: itemProps, item }">
      <v-list-item
        v-bind="itemProps"
        :subtitle="formatPhone(item.raw.phone) || item.raw.email || undefined"
      />
    </template>
  </v-autocomplete>
</template>
