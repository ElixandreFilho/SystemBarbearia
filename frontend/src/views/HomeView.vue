<script setup lang="ts">
import { reactive, ref, watch } from "vue";

import SchedulePanel from "../components/SchedulePanel.vue";
import ServicesPanel from "../components/ServicesPanel.vue";
import ShopPhoto from "../components/ShopPhoto.vue";
import { useBooking } from "../composables/useBooking";
import { clearDraft, saveDraft } from "../utils/bookingDraft";
import { scrollToPanel } from "../utils/scroll";

const booking = reactive(useBooking());
const servicesPanel = ref<InstanceType<typeof ServicesPanel> | null>(null);

// Guardar a escolha a cada mudança faz qualquer caminho até o login levá-la junto.
watch(
  () => [booking.started, booking.ready, booking.time, booking.serviceIds],
  () => {
    // Até a agenda carregar não dá para saber se a escolha trazida ainda vale.
    if (!booking.started) return;
    if (booking.ready)
      saveDraft({
        date: booking.day,
        time: booking.time,
        serviceIds: booking.serviceIds,
      });
    else clearDraft();
  },
);
</script>

<template>
  <main class="client-content">
    <div class="client-container">
      <header class="client-intro">
        <ShopPhoto />
        <div>
          <h1>Escolha seu horário</h1>
          <p>
            Veja a agenda à vontade. Você só entra na sua conta na hora de
            confirmar.
          </p>
        </div>
      </header>

      <div class="client-grid">
        <SchedulePanel
          :booking="booking"
          @select="scrollToPanel(servicesPanel?.$el)"
        />
        <ServicesPanel ref="servicesPanel" :booking="booking">
          <div class="client-actions">
            <v-btn class="save-button" to="/login" :disabled="!booking.ready"
              >Entrar e confirmar</v-btn
            >
            <v-btn
              class="secondary-button"
              to="/cadastro"
              :disabled="!booking.ready"
              >Criar conta e confirmar</v-btn
            >
          </div>
          <p class="client-hint">
            {{
              booking.ready
                ? "O horário só fica reservado depois que você confirmar."
                : "Escolha um horário livre e ao menos um serviço para continuar."
            }}
          </p>
        </ServicesPanel>
      </div>
    </div>
  </main>
</template>
