<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";

import { useAutoDismiss } from "../composables/useAutoDismiss";
import { sendPhoto } from "../services/api";
import { useOwnerStore } from "../stores/owner";
import { copyText } from "../utils/clipboard";
import {
  addDays,
  errorText,
  formatDate,
  formatDateLabel,
  formatMoney,
  parseDate,
} from "../utils/format";
import { barberAccessMessage } from "../utils/messages";
import { formatPhone, whatsappUrl, withoutNinthDigit } from "../utils/phone";
import { scrollToPanel } from "../utils/scroll";
import AppToast from "./AppToast.vue";
import PhotoPicker from "./PhotoPicker.vue";
import TemporaryPasswordDialog, {
  type TemporaryAccess,
} from "./TemporaryPasswordDialog.vue";
import UserAvatar from "./UserAvatar.vue";

interface Shop {
  id: string;
  slug: string;
  name: string;
  status: "TRIAL" | "ACTIVE" | "SUSPENDED";
  on_trial: boolean;
  due_on: string | null;
  monthly_price_cents: number | null;
  barber: {
    full_name: string;
    phone: string | null;
    email: string | null;
  } | null;
  bookings_this_month: number;
  avatar_id: string | null;
}

const TRIAL_DAYS = 14;
/** Com quantos dias de antecedência um prazo passa a pedir atenção. */
const DUE_SOON_DAYS = 3;
const STATUS = {
  TRIAL: { label: "Em teste", dot: "status-dot--trial" },
  ACTIVE: { label: "Ativa", dot: "status-dot--on" },
  SUSPENDED: { label: "Suspensa", dot: "status-dot--off" },
};
const DUE_TEXT = {
  TRIAL: {
    past: "Teste terminou em",
    today: "Teste termina hoje",
    next: "Teste até",
  },
  ACTIVE: { past: "Venceu em", today: "Vence hoje", next: "Vence em" },
};

const owner = useOwnerStore();
const shops = ref<Shop[]>([]);
const loading = ref(true);
const loadFailed = ref(false);
const saving = ref(false);
const errorMessage = ref("");
const successMessage = ref("");
useAutoDismiss([errorMessage, successMessage]);

const today = ref(formatDate(new Date()));
const daysLeft = (date: string) =>
  Math.round(
    (parseDate(date).getTime() - parseDate(today.value).getTime()) / 86_400_000,
  );

function dueInfo({ status, due_on }: Shop) {
  if (status === "SUSPENDED") return null;
  if (!due_on) return { text: "Sem vencimento definido", tone: "" };
  const days = daysLeft(due_on);
  const text = DUE_TEXT[status];
  return {
    text:
      days === 0
        ? text.today
        : `${days < 0 ? text.past : text.next} ${formatDateLabel(due_on)}`,
    tone: days < 0 ? "late" : days <= DUE_SOON_DAYS ? "soon" : "",
  };
}

/** Prazos vencidos ou próximos aparecem primeiro. */
const cards = computed(() => {
  const order = ["late", "soon", ""];
  return shops.value
    .map((shop) => ({ shop, due: dueInfo(shop) }))
    .sort(
      (a, b) =>
        order.indexOf(a.due?.tone ?? "") - order.indexOf(b.due?.tone ?? ""),
    );
});
const needAttention = computed(
  () => cards.value.filter(({ due }) => due?.tone).length,
);
const summary = computed(() => {
  const total = shops.value.length;
  const count = (status: Shop["status"]) =>
    shops.value.filter((shop) => shop.status === status).length;
  return [
    total === 1 ? "1 barbearia" : `${total} barbearias`,
    count("TRIAL") && `${count("TRIAL")} em teste`,
    count("SUSPENDED") &&
      `${count("SUSPENDED")} ${count("SUSPENDED") === 1 ? "suspensa" : "suspensas"}`,
  ]
    .filter(Boolean)
    .join(" · ");
});

async function load() {
  today.value = formatDate(new Date());
  try {
    shops.value = await owner.request<Shop[]>("/shops");
    loadFailed.value = false;
  } catch (error) {
    loadFailed.value = !shops.value.length;
    errorMessage.value = errorText(error, "Não foi possível carregar a lista.");
  } finally {
    loading.value = false;
  }
}
void load();
const refresh = () => {
  if (document.visibilityState === "visible") void load();
};
document.addEventListener("visibilitychange", refresh);
onBeforeUnmount(() =>
  document.removeEventListener("visibilitychange", refresh),
);

function replaceShop(saved: Shop) {
  shops.value = shops.value.map((shop) =>
    shop.id === saved.id
      ? { ...saved, bookings_this_month: shop.bookings_this_month }
      : shop,
  );
}

// Cadastro e edição
const formPanel = ref<HTMLElement | null>(null);
const formKey = ref(0);
const editing = ref<Shop | null>(null);
const emptyForm = () => ({
  name: "",
  slug: "",
  barber_name: "",
  barber_phone: "",
  barber_email: "",
  on_trial: true,
  price: "",
  due_on: addDays(today.value, TRIAL_DAYS),
});
const form = ref(emptyForm());
const slugEdited = ref(false);
/** Vai para o servidor só ao salvar; indefinida quando não mudou. */
const photo = ref<Blob | null>();
const requiredRule = (value: string) =>
  Boolean(value?.trim()) || "Preencha este campo.";

/** "Barbearia do João" vira "barbearia-do-joao", como no servidor. */
const slugify = (value: string) =>
  value
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 60)
    .replace(/-$/, "");
watch(
  () => form.value.name,
  (name) => {
    if (!editing.value && !slugEdited.value) form.value.slug = slugify(name);
  },
);

function resetForm() {
  editing.value = null;
  slugEdited.value = false;
  photo.value = undefined;
  form.value = emptyForm();
  // Remonta os campos: sem isso, os obrigatórios vazios já nasceriam em vermelho.
  formKey.value += 1;
}

function openNew() {
  resetForm();
  scrollToPanel(formPanel.value);
}

function openEdit(shop: Shop) {
  resetForm();
  editing.value = shop;
  form.value = {
    name: shop.name,
    slug: shop.slug,
    barber_name: shop.barber?.full_name ?? "",
    barber_phone: formatPhone(shop.barber?.phone),
    barber_email: shop.barber?.email ?? "",
    on_trial: shop.on_trial,
    price:
      shop.monthly_price_cents === null
        ? ""
        : (shop.monthly_price_cents / 100).toFixed(2).replace(".", ","),
    due_on: shop.due_on ?? "",
  };
  scrollToPanel(formPanel.value);
}

/** Ao sair do teste, a data antiga era a do fim do teste, não a do vencimento. */
function changeTrial(onTrial: boolean) {
  const saved = editing.value;
  form.value.due_on =
    saved && saved.on_trial === onTrial ? (saved.due_on ?? "") : "";
}

/** "49,90", "49.90" e "1.200,00" em centavos; vazio é sem preço; inválido é undefined. */
function parsePrice(value: string): number | null | undefined {
  const text = value.replace(/R\$|\s/g, "");
  if (!text) return null;
  const plain =
    text.includes(",") || /^\d{1,3}(\.\d{3})+$/.test(text)
      ? text.replace(/\./g, "").replace(",", ".")
      : text;
  return /^\d+(\.\d{1,2})?$/.test(plain)
    ? Math.round(Number(plain) * 100)
    : undefined;
}

/** Os dados já foram salvos: uma falha aqui não desfaz o cadastro, só avisa. */
async function savePhoto(id: string) {
  if (photo.value === undefined) return;
  try {
    replaceShop(
      await sendPhoto<Shop>(
        `/owner/shops/${id}/avatar`,
        photo.value,
        owner.accessToken ?? undefined,
      ),
    );
  } catch (error) {
    errorMessage.value = `Os dados foram salvos, mas a foto não. ${errorText(error, "")}`;
  }
}

async function save() {
  errorMessage.value = "";
  const { name, slug, barber_name, barber_phone, barber_email, on_trial } =
    form.value;
  const price = parsePrice(form.value.price);
  const barberMissing =
    !barber_name.trim() ||
    (!barber_phone.trim() && !(editing.value && barber_email.trim()));
  if (
    !name.trim() ||
    ((!editing.value || editing.value.barber) && barberMissing)
  ) {
    errorMessage.value =
      "Preencha o nome da barbearia, o responsável e o WhatsApp dele.";
    return;
  }
  if (price === undefined) {
    errorMessage.value = "Confira o valor mensal, por exemplo 49,90.";
    return;
  }
  const barber = {
    barber_name,
    barber_phone: barber_phone.trim() || null,
    barber_email: barber_email.trim() || null,
  };
  const plan = {
    monthly_price_cents: price,
    due_on: form.value.due_on || null,
  };
  saving.value = true;
  try {
    if (editing.value) {
      replaceShop(
        await owner.request<Shop>(`/shops/${editing.value.id}`, "PATCH", {
          name,
          on_trial,
          ...plan,
          ...(editing.value.barber ? barber : {}),
        }),
      );
      await savePhoto(editing.value.id);
      if (!errorMessage.value) successMessage.value = "Alterações salvas.";
    } else {
      const created = await owner.request<{
        shop: Shop;
        temporary_password: string;
      }>("/shops", "POST", { name, slug, ...barber, ...plan });
      shops.value = [created.shop, ...shops.value];
      await savePhoto(created.shop.id);
      showAccess(created.shop, created.temporary_password, true);
    }
    resetForm();
  } catch (error) {
    errorMessage.value = errorText(error, "Não foi possível salvar.");
  } finally {
    saving.value = false;
  }
}

// Senha provisória do barbeiro
const access = ref<TemporaryAccess | null>(null);
const accessMessage = ref("");
const accessUrl = computed(() =>
  whatsappUrl(access.value?.phone, accessMessage.value),
);
const accessRetryUrl = computed(() =>
  whatsappUrl(withoutNinthDigit(access.value?.phone), accessMessage.value),
);

function showAccess(shop: Shop, password: string, isNew = false) {
  if (!shop.barber) return;
  const { full_name, phone } = shop.barber;
  accessMessage.value = barberAccessMessage(
    full_name,
    password,
    shop.name,
    shopLink(shop),
    phone ? "telefone" : "e-mail",
    isNew,
  );
  access.value = { full_name, phone, password };
}

// Suspender, reativar e gerar senha pedem confirmação
type Action = "suspend" | "reactivate" | "temporary-password";
const pending = ref<{ action: Action; shop: Shop } | null>(null);
const processing = ref(false);
const pendingText = computed(() => {
  const name = pending.value?.shop.name;
  switch (pending.value?.action) {
    case "suspend":
      return {
        title: "Suspender barbearia?",
        message: `O barbeiro e os clientes de ${name} não conseguirão entrar nem agendar. O link mostrará "Agenda temporariamente indisponível". Nada é apagado, e tudo volta ao reativar.`,
        confirm: "Suspender",
      };
    case "reactivate":
      return {
        title: "Reativar barbearia?",
        message: `${name} volta a funcionar na hora, com os mesmos dados.`,
        confirm: "Reativar",
      };
    default:
      return {
        title: "Gerar nova senha?",
        message: `A senha atual de ${pending.value?.shop.barber?.full_name} deixa de funcionar, e os aparelhos conectados saem da conta.`,
        confirm: "Gerar senha",
      };
  }
});

async function confirmPending() {
  if (!pending.value) return;
  const { action, shop } = pending.value;
  const path = `/shops/${shop.id}/${action}`;
  processing.value = true;
  errorMessage.value = "";
  try {
    if (action === "temporary-password") {
      const { temporary_password } = await owner.request<{
        temporary_password: string;
      }>(path, "POST");
      showAccess(shop, temporary_password);
    } else {
      replaceShop(await owner.request<Shop>(path, "POST"));
      successMessage.value =
        action === "suspend"
          ? `${shop.name} foi suspensa.`
          : `${shop.name} foi reativada.`;
    }
    pending.value = null;
  } catch (error) {
    errorMessage.value = errorText(error, "Não foi possível concluir.");
  } finally {
    processing.value = false;
  }
}

const shopLink = ({ slug }: Pick<Shop, "slug">) => `${location.origin}/${slug}`;

async function copyLink(shop: Shop) {
  if (await copyText(shopLink(shop)))
    successMessage.value = `Link de ${shop.name} copiado.`;
  else errorMessage.value = `Não foi possível copiar. O link é ${shopLink(shop)}`;
}
</script>

<template>
  <main class="client-content">
    <AppToast
      :error="errorMessage"
      :success="successMessage"
      @dismiss="
        errorMessage = '';
        successMessage = '';
      "
    />
    <div class="client-container">
      <header class="client-intro">
        <div>
          <h1>Barbearias</h1>
          <p>{{ loading ? "Carregando…" : summary }}</p>
        </div>
        <v-btn
          class="new-appointment-button"
          prepend-icon="mdi-plus"
          @click="openNew"
          >Nova</v-btn
        >
      </header>
      <div class="client-grid">
        <section class="panel" aria-labelledby="shops-title">
          <header class="panel-heading">
            <span class="panel-icon" aria-hidden="true"
              ><v-icon icon="mdi-storefront-outline"
            /></span>
            <div>
              <h2 id="shops-title">Cadastradas</h2>
              <p :class="{ 'due--soon': needAttention }">
                {{
                  needAttention
                    ? `${needAttention} com prazo vencido ou perto do fim`
                    : "Nenhum prazo pede atenção agora"
                }}
              </p>
            </div>
          </header>
          <v-progress-linear
            v-if="loading"
            indeterminate
            color="steel-blue"
            aria-label="Carregando barbearias"
          />
          <div v-else-if="loadFailed" class="panel-empty">
            <p>Não foi possível carregar as barbearias.</p>
            <v-btn class="secondary-button" @click="load"
              >Tentar novamente</v-btn
            >
          </div>
          <p v-else-if="!shops.length" class="panel-empty">
            Nenhuma barbearia cadastrada.
          </p>
          <div class="panel-list">
            <article
              v-for="{ shop, due } in cards"
              :key="shop.id"
              class="list-card shop-card"
              :class="{ 'list-card--inactive': shop.status === 'SUSPENDED' }"
            >
              <UserAvatar
                class="list-card-avatar"
                :name="shop.name"
                :avatar-id="shop.avatar_id"
              />
              <div class="list-card-main">
                <strong>{{ shop.name }}</strong>
                <a
                  class="shop-link"
                  :href="shopLink(shop)"
                  target="_blank"
                  rel="noopener noreferrer"
                  >/{{ shop.slug }}</a
                >
                <template v-if="shop.barber">
                  <span>{{ shop.barber.full_name }}</span>
                  <a
                    v-if="whatsappUrl(shop.barber.phone)"
                    class="shop-link shop-link--whatsapp"
                    :href="whatsappUrl(shop.barber.phone)"
                    target="_blank"
                    rel="noopener noreferrer"
                    :aria-label="`Abrir WhatsApp de ${shop.barber.full_name}: ${formatPhone(shop.barber.phone)}`"
                    ><v-icon
                      icon="mdi-whatsapp"
                      size="17"
                      aria-hidden="true"
                    />{{ formatPhone(shop.barber.phone) }}</a
                  >
                  <span v-else>{{
                    shop.barber.phone || "Sem telefone cadastrado"
                  }}</span>
                </template>
                <span v-else>Sem barbeiro cadastrado</span>
              </div>
              <div class="list-card-meta">
                <span class="status-dot" :class="STATUS[shop.status].dot">{{
                  STATUS[shop.status].label
                }}</span>
                <strong>{{
                  shop.monthly_price_cents === null
                    ? "Sem preço"
                    : `${formatMoney(shop.monthly_price_cents)}/mês`
                }}</strong>
                <span
                  v-if="due"
                  class="shop-note"
                  :class="due.tone && `due--${due.tone}`"
                  >{{ due.text }}</span
                >
                <span class="shop-note"
                  >{{ shop.bookings_this_month }}
                  {{
                    shop.bookings_this_month === 1
                      ? "agendamento no mês"
                      : "agendamentos no mês"
                  }}</span
                >
              </div>
              <div class="list-card-actions">
                <button
                  class="icon-action"
                  type="button"
                  :aria-label="`Editar ${shop.name}`"
                  @click="openEdit(shop)"
                >
                  <v-icon icon="mdi-pencil-outline" size="18" />
                </button>
                <v-menu location="bottom end">
                  <template #activator="{ props }">
                    <button
                      v-bind="props"
                      class="icon-action"
                      type="button"
                      :aria-label="`Mais ações de ${shop.name}`"
                    >
                      <v-icon icon="mdi-dots-vertical" size="18" />
                    </button>
                  </template>
                  <v-list>
                    <v-list-item
                      prepend-icon="mdi-content-copy"
                      title="Copiar link"
                      @click="copyLink(shop)"
                    />
                    <v-list-item
                      v-if="shop.barber"
                      prepend-icon="mdi-key-outline"
                      title="Nova senha do barbeiro"
                      @click="pending = { action: 'temporary-password', shop }"
                    />
                    <v-list-item
                      v-if="shop.status === 'SUSPENDED'"
                      prepend-icon="mdi-play-circle-outline"
                      title="Reativar"
                      @click="pending = { action: 'reactivate', shop }"
                    />
                    <v-list-item
                      v-else
                      prepend-icon="mdi-pause-circle-outline"
                      title="Suspender"
                      @click="pending = { action: 'suspend', shop }"
                    />
                  </v-list>
                </v-menu>
              </div>
            </article>
          </div>
        </section>

        <section
          ref="formPanel"
          class="panel panel--form panel--sticky"
          aria-labelledby="shop-form-title"
        >
          <header class="panel-heading">
            <span class="panel-icon" aria-hidden="true"
              ><v-icon
                :icon="
                  editing ? 'mdi-store-edit-outline' : 'mdi-store-plus-outline'
                "
            /></span>
            <div>
              <h2 id="shop-form-title">
                {{ editing ? "Editar barbearia" : "Nova barbearia" }}
              </h2>
              <p>{{ editing ? editing.name : "Cria o link e o acesso" }}</p>
            </div>
          </header>
          <v-form :key="formKey" class="panel-fields" @submit.prevent="save">
            <PhotoPicker
              v-model="photo"
              :name="form.name"
              :avatar-id="editing?.avatar_id"
              label="foto da barbearia"
              @failed="errorMessage = $event"
            />
            <v-text-field
              v-model="form.name"
              label="Nome da barbearia"
              maxlength="160"
              variant="outlined"
              :rules="[requiredRule]"
            />
            <v-text-field
              v-if="!editing"
              v-model="form.slug"
              label="Link"
              prefix="/"
              hint="Não muda depois de criada"
              persistent-hint
              maxlength="60"
              autocapitalize="none"
              spellcheck="false"
              variant="outlined"
              @update:model-value="slugEdited = true"
              @blur="form.slug = slugify(form.slug)"
            />
            <template v-if="!editing || editing.barber">
              <v-text-field
                v-model="form.barber_name"
                label="Responsável"
                maxlength="120"
                autocomplete="off"
                variant="outlined"
                :rules="[requiredRule]"
              />
              <v-text-field
                v-model="form.barber_phone"
                label="WhatsApp com DDD"
                placeholder="(85) 99999-0000"
                type="tel"
                maxlength="30"
                autocomplete="off"
                variant="outlined"
                @blur="form.barber_phone = formatPhone(form.barber_phone)"
              />
              <v-text-field
                v-model="form.barber_email"
                label="E-mail (opcional)"
                type="email"
                autocomplete="off"
                variant="outlined"
              />
            </template>
            <v-select
              v-if="editing"
              v-model="form.on_trial"
              label="Situação"
              :items="[
                { title: 'Em teste', value: true },
                { title: 'Ativa', value: false },
              ]"
              variant="outlined"
              @update:model-value="changeTrial"
            />
            <div class="panel-fields-row panel-fields-row--wide">
              <v-text-field
                v-model="form.price"
                label="Valor mensal"
                prefix="R$"
                placeholder="49,90"
                inputmode="decimal"
                maxlength="12"
                variant="outlined"
              />
              <v-text-field
                v-model="form.due_on"
                :label="
                  form.on_trial ? 'Fim do teste grátis' : 'Próximo vencimento'
                "
                type="date"
                variant="outlined"
              />
            </div>
            <p v-if="!editing" class="client-hint">
              Ao criar, o sistema gera uma senha provisória para você enviar ao
              barbeiro pelo WhatsApp.
            </p>
            <v-btn type="submit" class="save-button" block :loading="saving">{{
              editing ? "Salvar alterações" : "Criar barbearia"
            }}</v-btn>
            <v-btn
              v-if="editing"
              class="secondary-button"
              block
              @click="resetForm"
              >Cancelar edição</v-btn
            >
          </v-form>
        </section>
      </div>
    </div>

    <v-dialog
      :model-value="Boolean(pending)"
      max-width="440"
      :aria-label="pendingText.title"
      @update:model-value="(open: boolean) => !open && (pending = null)"
    >
      <v-card v-if="pending" class="confirmation-dialog">
        <v-card-title>{{ pendingText.title }}</v-card-title>
        <v-card-text>{{ pendingText.message }}</v-card-text>
        <v-card-actions>
          <v-btn
            class="secondary-button"
            :disabled="processing"
            @click="pending = null"
            >Voltar</v-btn
          >
          <v-btn
            :class="
              pending.action === 'suspend'
                ? 'danger-button'
                : 'modal-confirm-button'
            "
            :loading="processing"
            @click="confirmPending"
            >{{ pendingText.confirm }}</v-btn
          >
        </v-card-actions>
      </v-card>
    </v-dialog>

    <TemporaryPasswordDialog
      :access="access"
      person="o barbeiro"
      :url="accessUrl"
      @close="access = null"
    >
      <a
        v-if="accessRetryUrl"
        class="access-retry"
        :href="accessRetryUrl"
        target="_blank"
        rel="noopener noreferrer"
        >Não abriu? Tentar sem o 9</a
      >
    </TemporaryPasswordDialog>
  </main>
</template>

<style scoped>
.shop-card {
  align-items: start;
}

.shop-link {
  display: flex;
  width: fit-content;
  min-height: 32px;
  align-items: center;
  gap: 6px;
  color: var(--text-accent);
  font-size: 0.8rem;
  text-decoration: none;
  overflow-wrap: anywhere;
}

.shop-link:hover {
  text-decoration: underline;
}

.shop-link--whatsapp {
  color: var(--text-success);
}

.shop-note {
  color: var(--text-muted);
  font-size: 0.76rem;
}

.shop-note.due--soon,
.panel-heading p.due--soon {
  color: var(--text-warning);
  font-weight: 600;
}

.shop-note.due--late {
  color: var(--text-danger);
  font-weight: 600;
}

.status-dot--trial::before {
  background: var(--color-steel-blue);
}

.status-dot--off::before {
  background: var(--color-cancelled);
}

.access-retry {
  display: inline-flex;
  min-height: 40px;
  align-items: center;
  justify-self: center;
  color: var(--text-muted);
  font-size: 0.8rem;
}
</style>
