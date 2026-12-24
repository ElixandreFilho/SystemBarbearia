import { computed, ref, watchEffect } from "vue";
import { defineStore } from "pinia";

type Theme = "light" | "dark";

// index.html lê a mesma chave antes da primeira pintura, para a tela não piscar.
const STORAGE_KEY = "theme";

function savedChoice(): Theme | null {
  try {
    const value = localStorage.getItem(STORAGE_KEY);
    return value === "light" || value === "dark" ? value : null;
  } catch {
    return null;
  }
}

/** Tema claro ou noturno. Sem escolha da pessoa, acompanha o aparelho. */
export const useThemeStore = defineStore("theme", () => {
  const system = window.matchMedia("(prefers-color-scheme: light)");
  const systemIsLight = ref(system.matches);
  const choice = ref<Theme | null>(savedChoice());
  const isLight = computed(() =>
    choice.value ? choice.value === "light" : systemIsLight.value,
  );

  system.addEventListener("change", (event) => {
    systemIsLight.value = event.matches;
  });
  // Trocou em outra aba: esta acompanha.
  window.addEventListener("storage", (event) => {
    if (event.key === STORAGE_KEY) choice.value = savedChoice();
  });

  watchEffect(() => {
    document.documentElement.dataset.theme = isLight.value ? "light" : "dark";
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute("content", isLight.value ? "#ffffff" : "#0f1b2e");
  });

  function toggle() {
    choice.value = isLight.value ? "dark" : "light";
    try {
      localStorage.setItem(STORAGE_KEY, choice.value);
    } catch {
      // Sem armazenamento local, a escolha vale só nesta visita.
    }
  }

  return { isLight, toggle };
});
