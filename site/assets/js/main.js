/* =====================================================================
   main.js — arranque. Sin JS (o si algo falla aquí) la página se queda
   con el HTML estático en inglés, que ya es completo.
   ===================================================================== */
import { loadDictionaries, resolveInitialLang, persistLang, applyStaticI18n } from "./i18n.js";
import { readData, renderData, visibleSections } from "./render.js";
import { initTopbar } from "./topbar.js";
import { initForm } from "./form.js";

async function start() {
  const data = readData();
  try {
    await loadDictionaries();
  } catch (e) {
    return;   // sin traducciones: se queda el HTML estático en inglés
  }

  const topbar = initTopbar(visibleSections(data));
  const form = initForm();

  function setLang(lang) {
    persistLang(lang);
    document.querySelectorAll(".lang button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
    applyStaticI18n();
    if (data) renderData(data);
    form.relocalize();
    topbar.relocalize();
  }

  document.querySelectorAll(".lang button").forEach(b => b.addEventListener("click", () => setLang(b.dataset.lang)));
  setLang(resolveInitialLang());
}

start();
