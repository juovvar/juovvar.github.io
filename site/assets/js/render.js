/* =====================================================================
   render.js — pinta la página a partir de #portfolio-data.
   Todo texto que viene de la API pasa por esc() antes de entrar al HTML.
   ===================================================================== */
import { t, state, fmt } from "./i18n.js";

export const CONFIG = {
  github: "https://github.com/juovvar",
  linkedin: "https://www.linkedin.com/in/juanjoseoviedovarona",
  email: "juovvar@gmail.com",
  cv: { en: "assets/cv/Juan-Jose-Oviedo-CV-EN.pdf", es: "assets/cv/Juan-Jose-Oviedo-CV-ES.pdf" },
  source: "https://github.com/juovvar/juovvar.github.io"
};

/* Secciones en orden. "intro" y "projects" siempre se muestran;
   activity y contact se pueden ocultar con SITE_CONFIG.sections. */
const ALL_SECTIONS = [
  { id: "intro", key: "sheet", always: true },
  { id: "projects", key: "s01", always: true },
  { id: "activity", key: "s02" },
  { id: "contact", key: "s03" }
];

/* Secciones visibles con numeración consecutiva (00, 01, 02…). */
export function visibleSections(data) {
  const flags = data?.sections || {};
  return ALL_SECTIONS
    .filter(s => s.always || flags[s.id] !== false)
    .map((s, i) => ({ ...s, num: fmt.pad2(i) }));
}

/* Lee el JSON que inyecta el build. null si no existe o no es válido. */
export function readData() {
  const el = document.getElementById("portfolio-data");
  if (!el) return null;
  try { return JSON.parse(el.textContent); } catch (e) { return null; }
}

export const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const host = u => { try { return new URL(u).host; } catch (e) { return u; } };
const fileName = p => String(p).split("/").pop();

/* Texto visible de LinkedIn derivado de CONFIG.linkedin */
const linkedinText = () => {
  try {
    const u = new URL(CONFIG.linkedin);
    const path = u.pathname.replace(/\/+$/, "");
    return { path, full: u.host.replace(/^www\./, "") + path };
  } catch (e) { return { path: CONFIG.linkedin, full: CONFIG.linkedin }; }
};

/* Íconos SVG de trazo (decorativos; el texto siempre acompaña) */
export const ICON = {
  out: '<svg class="icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M5 11 11 5M6 5h5v5"/></svg>',
  down: '<svg class="icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M8 3v8M4.5 7.5 8 11l3.5-3.5M3 13.5h10"/></svg>',
  check: '<svg class="icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="m3.5 8.5 3 3 6-7"/></svg>',
  cross: '<svg class="icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="m4 4 8 8M12 4l-8 8"/></svg>',
  warn: '<svg class="icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><circle cx="8" cy="8" r="6"/><path d="M8 4.8v3.8M8 10.8v.4"/></svg>'
};

const login = data => data.profile?.login || "juovvar";

/* ---------------------------------------------------------------------
   Secciones: ocultar las desactivadas y renumerar las visibles
   --------------------------------------------------------------------- */
function renderSections(data) {
  const visible = visibleSections(data);
  ALL_SECTIONS.forEach(s => {
    const el = document.getElementById(s.id);
    if (!el) return;
    const v = visible.find(x => x.id === s.id);
    el.hidden = !v;
    const num = el.querySelector(".section__num");
    if (v && num) num.textContent = v.num;
  });
}

function renderHeader(data) {
  const rev = document.getElementById("rev-date");
  rev.dateTime = data.generatedAt;
  rev.textContent = data.generatedAt.slice(0, 10);

  const cvItem = () => {
    if (!data.cv?.enabled) return "";
    const file = CONFIG.cv[state.lang];
    return `<li><span class="label">${t("cv")} · ${state.lang.toUpperCase()}</span><a href="${esc(file)}" download="${esc(fileName(file))}">${t("cvAction")} ${ICON.down}</a></li>`;
  };
  document.getElementById("intro-links").innerHTML = `
    <li><span class="label">${t("github")}</span><a href="${CONFIG.github}" rel="noopener">${esc(host(CONFIG.github))}/${esc(login(data))} ${ICON.out}</a></li>
    <li><span class="label">${t("linkedin")}</span><a href="${esc(CONFIG.linkedin)}" rel="noopener">${esc(linkedinText().path)} ${ICON.out}</a></li>
    <li><span class="label">${t("email")}</span><a href="mailto:${CONFIG.email}">${CONFIG.email}</a></li>
    ${cvItem()}`;

  const altEmail = document.getElementById("alt-email");
  altEmail.href = `mailto:${CONFIG.email}`; altEmail.textContent = CONFIG.email;
  const altIn = document.getElementById("alt-profile");
  altIn.href = CONFIG.linkedin; altIn.innerHTML = `${esc(linkedinText().full)} ${ICON.out}`;
}

/* Solo se muestra CI cuando hay workflow: "passing" o "failing". "none" → nada. */
const hasCI = ci => ci === "passing" || ci === "failing";
function ciBadge(ci) {
  if (!hasCI(ci)) return "";
  const map = {
    passing: ["ci--passing", ICON.check, t("ciPassing")],
    failing: ["ci--failing", ICON.cross, t("ciFailing")]
  };
  const [cls, icon, text] = map[ci];
  return `<span class="ci ${cls}"><span class="sr-only">${t("ciLabel")}: </span>${icon}${text}</span>`;
}

const stackList = s => `<ul class="stack">${(s || []).map(x => `<li>${esc(x)}</li>`).join("")}</ul>`;
const partNo = i => `P-${fmt.pad2(i + 1)}`;
const desc = p => esc(p.description?.[state.lang] ?? p.description?.en ?? "");
const updatedTime = iso => `<time datetime="${esc(iso)}" title="${esc(fmt.date(iso, { dateStyle: "long", timeStyle: "short" }))}">${esc(fmt.relative(iso))}<small>${esc(fmt.date(iso))}</small></time>`;

function renderFeatured(p, data) {
  const demoLink = p.demo
    ? `<a class="featured__link featured__link--demo" href="${esc(p.demo)}" rel="noopener"><span class="label">${t("demo")}</span><span class="go">${t("liveDemo")} ${ICON.out}</span></a>`
    : `<div class="featured__link featured__link--demo"><span class="label">${t("demo")}</span><span class="muted-val">— ${t("notDeployed")}</span></div>`;
  return `
  <article class="featured cells" aria-labelledby="feat-name">
    <div class="featured__main">
      <p class="part">${partNo(0)} · ${t("featured")}</p>
      <h3 class="featured__name" id="feat-name">${esc(p.name)}</h3>
      <p class="featured__repo">${esc(login(data))}/${esc(p.repo)}</p>
      <p class="featured__desc">${desc(p)}</p>
    </div>
    <div class="featured__spec">
      <table class="datatable">
        <tbody>
          <tr><th scope="row" class="label">${t("stack")}</th><td>${stackList(p.stack)}</td></tr>
          <tr><th scope="row" class="label">${t("updated")}</th><td>${updatedTime(p.pushedAt)}</td></tr>
          ${p.license ? `<tr><th scope="row" class="label">${t("license")}</th><td>${esc(p.license)}</td></tr>` : ""}
          ${hasCI(p.ci) ? `<tr><th scope="row" class="label">${t("ci")}</th><td>${ciBadge(p.ci)}</td></tr>` : ""}
        </tbody>
      </table>
    </div>
    ${demoLink}
    <a class="featured__link featured__link--repo" href="${esc(p.url)}" rel="noopener"><span class="label">${t("repo")}</span><span class="go">${t("sourceCode")} ${ICON.out}</span></a>
  </article>`;
}

function renderCard(p, i) {
  const id = `card-${i}`;
  return `
  <article class="card" aria-labelledby="${id}">
    <div class="card__top"><span class="part">${partNo(i)}</span>${ciBadge(p.ci)}</div>
    <h3 class="card__name" id="${id}">${esc(p.name)}</h3>
    <p class="card__desc" title="${desc(p)}">${desc(p)}</p>
    <dl class="card__specs">
      <dt class="label">${t("stack")}</dt><dd>${stackList(p.stack)}</dd>
      <dt class="label">${t("updated")}</dt><dd><time datetime="${esc(p.pushedAt)}" title="${esc(fmt.date(p.pushedAt, { dateStyle: "long" }))}">${esc(fmt.relative(p.pushedAt))}</time></dd>
    </dl>
    <div class="card__links">
      ${p.demo ? `<a class="ext" href="${esc(p.demo)}" rel="noopener">${t("demo")} ${ICON.out}</a>` : `<span class="muted-val">${t("demo")} — ${t("notDeployed")}</span>`}
      <a class="ext" href="${esc(p.url)}" rel="noopener">${t("repo")} ${ICON.out}</a>
    </div>
  </article>`;
}

function renderProjects(data) {
  const root = document.getElementById("projects-root");
  const pinned = (data.pinned || []).slice(0, 6);
  document.getElementById("projects-meta").textContent = pinned.length ? t("pinnedMeta", { n: pinned.length }) : "";
  if (!pinned.length) {
    root.innerHTML = `<div class="empty"><p>${t("noProjects")}</p><p><a class="ext" href="${CONFIG.github}?tab=repositories" rel="noopener">${t("seeGithub")} ${ICON.out}</a></p></div>`;
    return;
  }
  const [first, ...rest] = pinned;
  let html = renderFeatured(first, data);
  if (rest.length) {
    html += `<div class="cards cells" data-count="${rest.length}" data-rem="${rest.length % 3}" data-odd="${rest.length % 2}">
      ${rest.map((p, i) => renderCard(p, i + 1)).join("")}
    </div>`;
  }
  root.innerHTML = html;
}

function commitMsg(msg) {
  const m = String(msg).match(/^([a-z]+(?:\([^)]*\))?!?:)\s*(.*)$/i);
  return m ? `<span class="log__type">${esc(m[1])}</span> ${esc(m[2])}` : esc(msg);
}

function renderActivity(data) {
  const root = document.getElementById("activity-root");
  if (!root) return;
  const commits = Array.isArray(data.recentCommits) ? data.recentCommits.slice(0, 5) : [];
  const langs = Array.isArray(data.topLanguages) ? data.topLanguages.slice(0, 3) : [];  // repos + 3 lenguajes = 4 celdas
  const repos = data.profile?.publicRepos;

  if (!commits.length) {
    root.innerHTML = `<div class="empty" role="status">
      <p>${t("activityEmpty")}</p>
      <p class="mono">${t("activityEmptyHint")} <a href="${CONFIG.github}" rel="noopener">github.com/${esc(login(data))}</a></p>
    </div>`;
    return;
  }

  const cellCount = langs.length + (Number.isFinite(repos) ? 1 : 0);
  const summary = `
    <dl class="summary cells" data-count="${cellCount}">
      ${Number.isFinite(repos) ? `<div><dt class="label">${t("publicRepos")}</dt><dd>${fmt.pad2(repos)}</dd></div>` : ""}
      ${langs.map(l => `<div><dt class="label">${esc(l.name)}</dt><dd>${esc(fmt.percent(l.percent))}</dd></div>`).join("")}
    </dl>`;

  const rows = commits.map(c => `
    <li class="log__row grid12">
      <time class="log__date" datetime="${esc(c.date)}" title="${esc(fmt.relative(c.date))}">${esc(fmt.date(c.date, { day: "2-digit", month: "short", year: "numeric" }))}</time>
      <span class="log__repo"><a href="${CONFIG.github}/${encodeURIComponent(c.repo)}" rel="noopener">${esc(c.repo)}</a></span>
      <span class="log__msg" translate="no">${commitMsg(c.message)}</span>
    </li>`).join("");

  root.innerHTML = `${cellCount ? summary : ""}
    <div class="log" role="region" aria-label="${esc(t("s02"))}">
      <div class="log__row log__head grid12" aria-hidden="true">
        <span class="label">${t("logDate")}</span>
        <span class="label">${t("logRepo")}</span><span class="label">${t("logMsg")}</span>
      </div>
      <ol>${rows}</ol>
    </div>`;
}

function renderFooter(data) {
  document.getElementById("footer-meta").innerHTML =
    `${esc(t("footerUpdated", { date: fmt.date(data.generatedAt, { dateStyle: "long" }) }))} · <a href="${CONFIG.source}" rel="noopener">${t("footerSource")}</a>`;
}

/* Pinta todo lo que depende de los datos (idempotente: se llama al cambiar de idioma). */
export function renderData(data) {
  renderSections(data);
  renderHeader(data);
  renderProjects(data);
  renderActivity(data);
  renderFooter(data);
}
