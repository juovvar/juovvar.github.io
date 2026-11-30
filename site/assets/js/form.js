/* =====================================================================
   form.js — formulario de contacto (Web3Forms).
   Única petición externa de la página: POST a api.web3forms.com.
   La access key llega en el campo oculto "access_key", que el build
   rellena con WEB3FORMS_KEY. Sin JS, el formulario se envía de forma
   nativa al mismo endpoint.
   ===================================================================== */
import { t } from "./i18n.js";
import { CONFIG, ICON, esc } from "./render.js";

const WEB3FORMS = { endpoint: "https://api.web3forms.com/submit", timeoutMs: 15000 };
const mockSubmit = false;   // true solo para pruebas sin red

export function initForm() {
  const form = document.getElementById("contact-form");
  if (!form) return { relocalize() {} };
  const btn = document.getElementById("f-submit");
  const btnText = document.getElementById("f-submit-text");
  const status = document.getElementById("form-status");
  const fields = ["name", "email", "message"];
  const el = name => form.elements[name];
  let current = "empty";
  let lastErrors = {};
  let submitted = false;

  form.noValidate = true;   // con JS, validación propia y accesible

  function validate() {
    const errs = {};
    const v = n => el(n).value.trim();
    if (!v("name")) errs.name = "errName";
    if (!v("email")) errs.email = "errEmailEmpty";
    else if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v("email"))) errs.email = "errEmailInvalid";
    if (!v("message")) errs.message = "errMessage";
    else if (v("message").length < 10) errs.message = "errMessageShort";
    return errs;
  }

  function showErrors(errs) {
    lastErrors = errs;
    fields.forEach(n => {
      const wrap = form.querySelector(`[data-field="${n}"]`);
      const msg = document.getElementById(`err-${n}`);
      const bad = !!errs[n];
      wrap.dataset.invalid = String(bad);
      el(n).setAttribute("aria-invalid", String(bad));
      msg.innerHTML = bad ? `${ICON.warn}<span>${esc(t(errs[n]))}</span>` : "";
    });
  }

  function setStatus(kind) {
    status.dataset.kind = kind || "";
    const n = Object.keys(lastErrors).length;
    const blocks = {
      errors: [ICON.warn, t("errorsTitle"), esc(t("errorsBody", { n }))],
      success: [ICON.check, t("successTitle"), esc(t("successBody"))],
      failure: [ICON.cross, t("failureTitle"), `${esc(t("failureBody"))} <a href="mailto:${CONFIG.email}">${CONFIG.email}</a>.`]
    };
    const b = blocks[kind];
    status.innerHTML = b ? `${b[0]}<div><p class="status-title">${esc(b[1])}</p><p>${b[2]}</p></div>` : "";
  }

  function setBusy(busy) {
    btn.disabled = busy;
    btn.setAttribute("aria-busy", String(busy));
    form.setAttribute("aria-busy", String(busy));
    fields.forEach(n => { el(n).readOnly = busy; });
    btnText.textContent = busy ? t("sending") : t("send");
  }

  function setState(s) {
    current = s;
    if (s === "sending") { showErrors({}); setStatus(""); setBusy(true); }
    if (s === "success") { setBusy(false); showErrors({}); form.reset(); submitted = false; setStatus("success"); relocalizeHidden(); }
    if (s === "failure") { setBusy(false); showErrors({}); setStatus("failure"); }
  }

  /* Cualquier fallo (red, bloqueo por extensión, timeout, HTTP ≠ 2xx o
     success:false) lanza un error → estado de fallo con el correo. */
  async function sendToWeb3Forms(fd) {
    if (!fd.get("access_key")) throw new Error("Missing access key");
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), WEB3FORMS.timeoutMs);
    try {
      const res = await fetch(WEB3FORMS.endpoint, {
        method: "POST", body: fd, headers: { Accept: "application/json" },
        signal: ctrl.signal, credentials: "omit", referrerPolicy: "strict-origin-when-cross-origin"
      });
      let json = {};
      try { json = await res.json(); } catch (e) { /* cuerpo no JSON */ }
      if (!res.ok || json.success !== true) throw new Error(json.message || `HTTP ${res.status}`);
    } finally {
      clearTimeout(timer);
    }
  }

  async function simulateSend() { await new Promise(r => setTimeout(r, 1400)); }

  async function submit(e) {
    e.preventDefault();
    if (current === "sending") return;
    submitted = true;
    const errs = validate();
    if (Object.keys(errs).length) {
      showErrors(errs); setStatus("errors"); current = "errors";
      el(Object.keys(errs)[0]).focus();
      return;
    }
    if (el("botcheck").value) { setState("success"); return; } // bot: descartar en silencio
    const fd = new FormData(form);
    setState("sending");
    try {
      await (mockSubmit ? simulateSend : sendToWeb3Forms)(fd);
      setState("success");
    } catch (err) {
      setState("failure");
    }
    status.focus();
  }

  form.addEventListener("submit", submit);
  // Revalidación en vivo solo después del primer intento
  form.addEventListener("input", e => {
    if (!submitted || !fields.includes(e.target.name)) return;
    const errs = validate();
    const only = {}; Object.keys(lastErrors).forEach(k => { if (errs[k]) only[k] = errs[k]; });
    if (errs[e.target.name] && lastErrors[e.target.name]) only[e.target.name] = errs[e.target.name];
    showErrors(only);
    if (!Object.keys(only).length && status.dataset.kind === "errors") setStatus("");
  });

  /* Asunto del correo en el idioma activo (campo oculto "subject") */
  function relocalizeHidden() {
    const subject = el("subject");
    if (subject) subject.value = t("formSubject");
  }

  return {
    relocalize() {
      btnText.textContent = current === "sending" ? t("sending") : t("send");
      showErrors(lastErrors);
      if (status.dataset.kind) setStatus(status.dataset.kind);
      relocalizeHidden();
    }
  };
}
