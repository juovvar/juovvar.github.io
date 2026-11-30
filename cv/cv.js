/* =====================================================================
   cv.js — renderiza la hoja de vida desde cv.local.json o, si no existe, cv.example.json (diseño:
   docs/design/cv.mockup.html). Módulo propio: sin estilos ni scripts en
   línea (CSP style-src/script-src 'self').

   Para exportar con Playwright (scripts/render_cv.py): abrir
   cv.html?lang=en|es, esperar window.CV_READY === true y usar
   page.pdf({ preferCSSPageSize: true, printBackground: true }).
   ===================================================================== */
const CONFIG = { langs: ["en", "es"], defaultLang: "en", storageKey: "jjov-cv-lang" };

/* Textos de la interfaz y títulos estándar de sección (ATS) */
const I18N = {
  en: {
    docTitle: name => name ? `${name} — CV` : "CV",
    toolbarTitle: "Curriculum vitae", print: "Print view", langGroup: "Language",
    fitOk: "Fits on 1 page", fitOver: mm => `Overflows page 1 by ${mm} mm`,
    summary: "Summary", projects: "Projects", skills: "Skills",
    education: "Education", courses: "Courses", languages: "Languages",
    repo: "Repo", demo: "Demo",
    skillLanguages: "Programming languages", skillDatabases: "Databases", skillTools: "Tools",
    statusInProgress: "In progress", statusDone: "Completed",
    exampleData: "example data",
    loadError: "Could not load the CV data (cv.local.json / cv.example.json).",
    loadHelp: "Open the CV through a local server from the repository root:"
  },
  es: {
    docTitle: name => name ? `${name} — Hoja de vida` : "Hoja de vida",
    toolbarTitle: "Hoja de vida", print: "Vista de impresión", langGroup: "Idioma",
    fitOk: "Cabe en 1 página", fitOver: mm => `Se pasa de la página 1 por ${mm} mm`,
    summary: "Perfil", projects: "Proyectos", skills: "Habilidades",
    education: "Formación", courses: "Cursos", languages: "Idiomas",
    repo: "Repo", demo: "Demo",
    skillLanguages: "Lenguajes", skillDatabases: "Bases de datos", skillTools: "Herramientas",
    statusInProgress: "En curso", statusDone: "Terminado",
    exampleData: "datos de ejemplo",
    loadError: "No se pudieron cargar los datos del CV (cv.local.json / cv.example.json).",
    loadHelp: "Abre la hoja de vida con un servidor local desde la raíz del repositorio:"
  }
};
const STATUS = { inProgress: "statusInProgress", done: "statusDone" };

/* =====================================================================
   ESTADO, IDIOMA Y UTILIDADES
   ===================================================================== */
const state = { lang: CONFIG.defaultLang };
let CV = null;
const $ = id => document.getElementById(id);
const t = (key, ...a) => { const v = I18N[state.lang][key] ?? I18N.en[key] ?? key; return typeof v === "function" ? v(...a) : v; };
const loc = v => (v && typeof v === "object" && !Array.isArray(v)) ? (v[state.lang] ?? v.en ?? "") : (v ?? "");
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
/* Texto escapado + [MARCADORES] envueltos para resaltarlos solo en pantalla */
const txt = s => esc(s).replace(/\[[^\]]+\]/g, m => `<span class="ph">${m}</span>`);
/* URL visible y clicable sin protocolo, www ni barra final */
const shortUrl = u => String(u).replace(/^https?:\/\//, "").replace(/^www\./, "").replace(/\/$/, "");
const safeUrl = u => /^(https?:|mailto:)/i.test(String(u)) ? String(u) : "#";
const link = u => `<a href="${esc(safeUrl(u))}">${esc(shortUrl(u))}</a>`;
const SEP = `<span class="sep"> · </span>`;

function resolveInitialLang() {
  const q = new URLSearchParams(location.search).get("lang");
  if (CONFIG.langs.includes(q)) return q;
  try { const s = localStorage.getItem(CONFIG.storageKey); if (CONFIG.langs.includes(s)) return s; } catch (e) { /* bloqueado */ }
  return CONFIG.defaultLang;
}

/* Papel: Letter por defecto (cv.css); A4 añade cv-a4.css con un <link> */
function applyPaper(paper) {
  if (paper !== "A4") return Promise.resolve();
  return new Promise(resolve => {
    const l = document.createElement("link");
    l.rel = "stylesheet";
    l.href = new URL("cv-a4.css", import.meta.url).href;
    l.onload = l.onerror = () => resolve();
    document.head.appendChild(l);
  });
}

/* =====================================================================
   RENDERIZADO
   ===================================================================== */
const section = (key, inner) =>
  /* Título exacto (Summary, Projects… / Perfil, Proyectos…) para los ATS */
  `<section class="cv-section" aria-labelledby="h-${key}">
    <h2 id="h-${key}">${t(key)}</h2>
    ${inner}
  </section>`;

function renderHead() {
  const c = CV.contact;
  const line1 = [esc(c.location), `<a href="mailto:${esc(c.email)}">${esc(c.email)}</a>`, link(c.web)];
  const line2 = [link(c.github), link(c.linkedin)];   // perfil de GitHub como texto visible (ATS)
  $("cv-head").innerHTML = `
    <h1 class="cv-name">${esc(CV.name)}</h1>
    <p class="cv-role">${txt(loc(CV.role))}</p>
    <p class="cv-contact">${line1.join(SEP)}</p>
    <p class="cv-contact">${line2.join(SEP)}</p>`;
}

function renderProject(p) {
  /* Texto visible corto ("Repo" / "Demo"); la URL completa va en el href */
  const links = [`<a href="${esc(safeUrl(p.repo))}">${t("repo")}</a>`];
  if (p.demo) links.push(`<a href="${esc(safeUrl(p.demo))}">${t("demo")}</a>`);
  return `
    <article class="cv-project">
      <div class="cv-project__head">
        <h3 class="cv-project__name">${txt(p.name)}</h3>
        ${p.year ? `<p class="cv-date">${txt(p.year)}</p>` : ""}
      </div>
      <p class="cv-project__meta">${(p.stack || []).map(esc).join(", ")}${SEP}${links.join(SEP)}</p>
      <ul class="cv-bullets">${(loc(p.bullets) || []).slice(0, 2).map(b => `<li>${txt(b)}</li>`).join("")}</ul>
    </article>`;
}

/* Curso: proveedor y estado en el texto (Sans); el año, si existe, va a la derecha en Mono */
function renderCourse(c) {
  const meta = [txt(c.provider), STATUS[c.status] ? t(STATUS[c.status]) : ""].filter(Boolean).join(" · ");
  return `
    <div class="cv-entry">
      <p><span class="cv-entry__title">${txt(c.name)}</span><span class="cv-entry__meta"> — ${meta}</span></p>
      ${c.year ? `<p class="cv-entry__date">${txt(c.year)}</p>` : ""}
    </div>`;
}

function renderBody() {
  const s = CV.skills;
  const html = [
    section("summary", `<p class="cv-summary">${txt(loc(CV.summary))}</p>`),

    section("projects", CV.projects.slice(0, 4).map(renderProject).join("")),

    section("skills", `<div class="cv-lines">
      <p><span class="key">${t("skillLanguages")}:</span> ${s.languages.map(esc).join(", ")}</p>
      <p><span class="key">${t("skillDatabases")}:</span> ${s.databases.map(esc).join(", ")}</p>
      <p><span class="key">${t("skillTools")}:</span> ${s.tools.map(esc).join(", ")}</p>
    </div>`),

    section("education", CV.education.map(e => `
      <div class="cv-entry">
        <p><span class="cv-entry__title">${txt(loc(e.degree))}</span><span class="cv-entry__meta"> — ${txt(e.school)}, ${txt(e.place)}</span></p>
        <p class="cv-entry__date">${txt(e.dates)}</p>
      </div>`).join("")),

    section("courses", CV.courses.map(renderCourse).join("")),

    section("languages", `<div class="cv-lines"><p>${CV.spokenLanguages
      .map(l => `<span class="key">${txt(loc(l.name))}:</span> ${txt(loc(l.level))}`).join(SEP)}</p></div>`)
  ];
  $("cv-body").innerHTML = html.join("");
}

/* Comprobación de una página (solo pantalla; ayuda de revisión) */
function checkFit() {
  const sheet = $("sheet");
  const probe = document.createElement("div");
  probe.className = "page-probe";
  document.body.appendChild(probe);
  const pageH = probe.getBoundingClientRect().height;
  probe.remove();
  /* Alto real ocupado: fin del contenido + margen inferior (el min-height de la hoja no cuenta) */
  const cs = getComputedStyle(sheet);
  const used = $("cv-body").getBoundingClientRect().bottom - sheet.getBoundingClientRect().top + parseFloat(cs.paddingBottom);
  const over = used - pageH;
  const fits = over <= 0.5;
  sheet.dataset.fits = String(fits);
  const fit = $("fit");
  fit.dataset.ok = String(fits);
  fit.textContent = fits ? `✓ ${t("fitOk")}` : `✕ ${t("fitOver", (over * 25.4 / 96).toFixed(1))}`;
  return fits;
}

function renderToolbar() {
  document.documentElement.lang = state.lang;
  document.title = t("docTitle", CV?.name);
  $("tb-title").textContent = usingExample ? `${t("toolbarTitle")} · ${t("exampleData")}` : t("toolbarTitle");
  $("print-btn").textContent = t("print");
  $("lang-group").setAttribute("aria-label", t("langGroup"));
  document.querySelectorAll("#lang-group button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.lang === state.lang)));
}

function render() {
  renderToolbar();
  if (!CV) return renderError();
  renderHead();
  renderBody();
  checkFit();
}

function renderError() {
  $("cv-head").innerHTML = `<h1 class="cv-name">${t("toolbarTitle")}</h1>`;
  $("cv-body").innerHTML = `
    <div class="cv-section cv-error" role="alert">
      <p><strong>${t("loadError")}</strong></p>
      <p>${t("loadHelp")}</p>
      <p><code>python -m http.server</code> → <code>http://localhost:8000/cv/cv.html</code></p>
    </div>`;
}

function setLang(lang) {
  state.lang = lang;
  try { localStorage.setItem(CONFIG.storageKey, lang); } catch (e) { /* bloqueado */ }
  try { const u = new URL(location.href); u.searchParams.set("lang", lang); history.replaceState(null, "", u); } catch (e) { /* file:// */ }
  render();
  if (CV) (document.fonts ? document.fonts.ready : Promise.resolve()).then(checkFit);
}

/* =====================================================================
   ARRANQUE
   ===================================================================== */
/* Datos reales en cv.local.json (ignorado por git; en CI lo escribe render_cv.py
   en una copia temporal desde el secret CV_DATA). Si no existe: cv.example.json. */
let usingExample = false;
async function loadCV() {
  const get = name => fetch(new URL(name, import.meta.url), { credentials: "same-origin", cache: "no-cache" });
  let res = await get("cv.local.json");
  if (res.status === 404) {
    usingExample = true;
    res = await get("cv.example.json");
  }
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

async function start() {
  document.querySelectorAll("#lang-group button").forEach(b => b.addEventListener("click", () => setLang(b.dataset.lang)));
  $("print-btn").addEventListener("click", () => window.print());
  try {
    CV = await loadCV();
    await applyPaper(CV.paper);
  } catch (e) {
    CV = null;
    window.CV_ERROR = String(e);
  }
  setLang(resolveInitialLang());
  await (document.fonts ? document.fonts.ready : Promise.resolve());
  if (CV) checkFit();
  window.CV_READY = Boolean(CV);
}

start();
