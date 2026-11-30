/* =====================================================================
   topbar.js — barra fija: rótulo de la sección activa (IntersectionObserver)
   y avance en la regla (requestAnimationFrame + transform).
   Recibe solo las secciones visibles, ya renumeradas.
   ===================================================================== */
import { t } from "./i18n.js";

const FADE_MS = 70;   // salida + entrada = 140 ms (≤ 150 ms)

export function initTopbar(sections) {
  const current = document.getElementById("topbar-current");
  const num = document.getElementById("topbar-num");
  const name = document.getElementById("topbar-name");
  const mark = document.getElementById("ruler-mark");
  const ruler = document.getElementById("ruler");
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
  let active = 0, fadeTimer = null;

  function paint() { num.textContent = sections[active].num; name.textContent = t(sections[active].key); }

  function setActive(i) {
    if (i === active) return;
    active = i;
    clearTimeout(fadeTimer);
    if (reduce.matches) { current.classList.remove("is-fading"); paint(); return; }
    current.classList.add("is-fading");
    fadeTimer = setTimeout(() => { paint(); current.classList.remove("is-fading"); }, FADE_MS);
  }

  /* Sección activa: la que cruza una franja fina al 40 % del alto de la ventana */
  if ("IntersectionObserver" in window) {
    const visible = new Set();
    const io = new IntersectionObserver(entries => {
      entries.forEach(e => {
        const i = sections.findIndex(s => s.id === e.target.id);
        if (e.isIntersecting) visible.add(i); else visible.delete(i);
      });
      if (visible.size) setActive(Math.max(...visible));
    }, { rootMargin: "-40% 0px -59% 0px", threshold: 0 });
    sections.forEach(s => { const el = document.getElementById(s.id); if (el) io.observe(el); });
  }

  /* Avance: porcentaje de scroll → translateX de la marca (CSSOM, permitido por la CSP) */
  let ticking = false;
  function update() {
    ticking = false;
    const max = document.documentElement.scrollHeight - window.innerHeight;
    const p = max > 0 ? Math.min(1, Math.max(0, window.scrollY / max)) : 0;
    const travel = ruler.clientWidth - mark.offsetWidth;
    mark.style.transform = `translateX(${(p * travel).toFixed(2)}px)`;
  }
  function request() { if (!ticking) { ticking = true; requestAnimationFrame(update); } }
  window.addEventListener("scroll", request, { passive: true });
  window.addEventListener("resize", request);
  if ("ResizeObserver" in window) new ResizeObserver(request).observe(document.body);  // cambios de alto del contenido
  request();

  return { relocalize: paint };
}
