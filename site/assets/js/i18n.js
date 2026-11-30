/* =====================================================================
   i18n.js — idioma activo, diccionarios (site/i18n/*.json) y formato.
   Inglés por defecto; ?lang=es o localStorage recuerdan la elección.
   ===================================================================== */
export const LANGS = ["en", "es"];
export const DEFAULT_LANG = "en";
const STORAGE_KEY = "jjov-lang";

const dict = {};
export const state = { lang: DEFAULT_LANG };

/* Carga los diccionarios de todos los idiomas (mismo origen). */
export async function loadDictionaries() {
  await Promise.all(LANGS.map(async lang => {
    const url = new URL(`../../i18n/${lang}.json`, import.meta.url);
    const res = await fetch(url, { credentials: "same-origin" });
    if (!res.ok) throw new Error(`i18n ${lang}: HTTP ${res.status}`);
    dict[lang] = await res.json();
  }));
}

/* t("key") · t("pinnedMeta", { n: 3 }) · plurales con key_one / key_other */
export function t(key, vars) {
  let v;
  if (vars && typeof vars.n === "number") {
    const form = new Intl.PluralRules(state.lang).select(vars.n);
    v = lookup(`${key}_${form}`) ?? lookup(`${key}_other`);
  }
  v = v ?? lookup(key) ?? key;
  return vars ? interpolate(v, vars) : v;
}

const lookup = k => dict[state.lang]?.[k] ?? dict.en?.[k];
const interpolate = (s, vars) => String(s).replace(/\{(\w+)\}/g, (m, name) => (name in vars ? String(vars[name]) : m));

export function resolveInitialLang() {
  const q = new URLSearchParams(location.search).get("lang");
  if (LANGS.includes(q)) return q;
  try { const s = localStorage.getItem(STORAGE_KEY); if (LANGS.includes(s)) return s; } catch (e) { /* almacenamiento bloqueado */ }
  return DEFAULT_LANG;
}

/* Cambia el idioma, lo recuerda y lo refleja en la URL. */
export function persistLang(lang) {
  state.lang = lang;
  document.documentElement.lang = lang;
  try { localStorage.setItem(STORAGE_KEY, lang); } catch (e) { /* almacenamiento bloqueado */ }
  try {
    const url = new URL(location.href);
    url.searchParams.set("lang", lang);
    history.replaceState(null, "", url);
  } catch (e) { /* file:// en algunos navegadores */ }
}

/* Textos estáticos marcados con data-i18n / data-i18n-attr="attr:key,…" */
export function applyStaticI18n(root = document) {
  root.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });
  root.querySelectorAll("[data-i18n-attr]").forEach(el => {
    el.dataset.i18nAttr.split(",").forEach(pair => {
      const [attr, key] = pair.split(":");
      el.setAttribute(attr.trim(), t(key.trim()));
    });
  });
  document.title = t("docTitle");
}

export const fmt = {
  date(iso, opts = { dateStyle: "medium" }) { return new Intl.DateTimeFormat(state.lang, opts).format(new Date(iso)); },
  relative(iso) {
    const rtf = new Intl.RelativeTimeFormat(state.lang, { numeric: "auto" });
    const s = (new Date(iso).getTime() - Date.now()) / 1000;
    const a = Math.abs(s);
    if (a < 60) return rtf.format(Math.round(s), "second");
    if (a < 3600) return rtf.format(Math.round(s / 60), "minute");
    if (a < 86400) return rtf.format(Math.round(s / 3600), "hour");
    if (a < 86400 * 7) return rtf.format(Math.round(s / 86400), "day");
    if (a < 86400 * 30) return rtf.format(Math.round(s / (86400 * 7)), "week");
    if (a < 86400 * 365) return rtf.format(Math.round(s / (86400 * 30)), "month");
    return rtf.format(Math.round(s / (86400 * 365)), "year");
  },
  percent(p) { return new Intl.NumberFormat(state.lang, { style: "percent" }).format(p / 100); },
  pad2: n => String(n).padStart(2, "0")
};
