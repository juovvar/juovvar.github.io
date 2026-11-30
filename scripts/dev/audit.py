"""Auditoría en navegador del sitio construido (solo desarrollo, fase 5).

Requisitos (no los instala el workflow):
    python -m pip install -r requirements-dev.txt
    python -m playwright install chromium

Uso (PowerShell, desde la raíz del repo):
    python scripts/dev/audit.py

Construye tres variantes de _site en una carpeta temporal a partir de
tests/fixtures/github_api.json (no toca _site/):
  · normal    datos reales grabados
  · ci        con CI passing/failing (para ver las insignias)
  · hostile   con HTML/JS malicioso en descripciones, stack y commits
y comprueba a 1440/768/390 px, en EN y ES:
  1. Solo peticiones al mismo origen; cero violaciones de CSP, errores de consola o de página.
  2. Clases e IDs del DOM final (incluido lo que genera el JS) sin palabras prohibidas.
  3. Contraste AA de todo el texto visible (4.5:1; 3:1 en texto grande).
  4. Foco visible en todo lo que se alcanza con Tab.
  5. Landmarks, un solo h1, sin scroll horizontal.
  6. prefers-reduced-motion: sin transiciones ni animaciones.
  7. Sin JavaScript: la página se lee completa en inglés y sin peticiones externas.
  8. hostile: el texto de la API se muestra escapado; nada se ejecuta.
  9. 404.html con su CSP y sin errores.
Sale con código 1 si algo falla. El informe queda en .screenshots/audit.json.
"""
from __future__ import annotations

import copy
import functools
import http.server
import json
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import build_data as bd  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "github_api.json"
OUT = ROOT / ".screenshots"
WIDTHS = (1440, 768, 390)
LANGS = ("en", "es")
FORBIDDEN = sorted({"ad", "ads", "advert", "banner", "sponsor", "promo", "social", "share", "popup", "modal",
                    "cookie", "newsletter", "subscribe", "linkedin", "twitter", "facebook", "track"})
HOSTILE = '<img src=x onerror="window.__pwned=1"><script>window.__pwned=2</script>"\'><b>x</b>'

INIT = r"""
window.__csp = [];
document.addEventListener("securitypolicyviolation", e => window.__csp.push(e.violatedDirective + " " + e.blockedURI));
"""

PROBE = r"""
({ forbidden }) => {
  const out = { names: [], contrast: [], landmarks: {}, h1: 0, hscroll: false };
  // 2. nombres
  const bad = n => n.toLowerCase().split(/[-_]+/).some(s => forbidden.includes(s));
  document.querySelectorAll("[class], [id]").forEach(el => {
    const cls = typeof el.className === "string" ? el.className : el.getAttribute("class") || "";
    [...cls.split(/\s+/), el.id].filter(Boolean).forEach(n => { if (bad(n)) out.names.push(n); });
  });
  // 3. contraste
  const parse = c => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null;
    const p = m[1].split(/[\s,/]+/).filter(Boolean).map(Number); return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; };
  const lin = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
  const lum = c => 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b);
  const over = (top, base) => ({ r: top.r * top.a + base.r * (1 - top.a), g: top.g * top.a + base.g * (1 - top.a), b: top.b * top.a + base.b * (1 - top.a), a: 1 });
  const bgOf = el => { const layers = [];
    for (let e = el; e; e = e.parentElement) { const c = parse(getComputedStyle(e).backgroundColor); if (c && c.a > 0) { layers.push(c); if (c.a >= 1) break; } }
    let base = { r: 255, g: 255, b: 255, a: 1 }; for (let i = layers.length - 1; i >= 0; i--) base = over(layers[i], base); return base; };
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const seen = new Set();
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const el = n.parentElement;
    if (!n.textContent.trim() || seen.has(el)) continue;
    seen.add(el);
    if (!el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
    const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2) continue;
    if (el.closest(".sr-only, .hp")) continue;
    const cs = getComputedStyle(el);
    const fg = parse(cs.color); const bg = bgOf(el);
    const L1 = lum(over(fg, bg)), L2 = lum(bg);
    const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    const size = parseFloat(cs.fontSize), weight = parseInt(cs.fontWeight, 10);
    const large = size >= 24 || (size >= 18.66 && weight >= 700);
    const min = large ? 3 : 4.5;
    if (ratio < min) out.contrast.push({ text: n.textContent.trim().slice(0, 40), cls: el.className, ratio: +ratio.toFixed(2), min });
  }
  // 5. estructura
  out.landmarks = { banner: !!document.querySelector("body header, [role=banner]"), main: document.querySelectorAll("main").length,
                    contentinfo: !!document.querySelector("body footer") };
  out.h1 = document.querySelectorAll("h1").length;
  out.hscroll = document.documentElement.scrollWidth > window.innerWidth;
  if (out.hscroll) {   // los elementos más profundos que se salen por la derecha
    out.overflow = [...document.querySelectorAll("body *")]
      .filter(e => e.getBoundingClientRect().right > window.innerWidth + 0.5 && ![...e.children].some(c => c.getBoundingClientRect().right > window.innerWidth + 0.5))
      .slice(0, 5).map(e => e.tagName.toLowerCase() + "." + (typeof e.className === "string" ? e.className : "") + " ← " + (e.parentElement?.className || ""));
  }
  return out;
}
"""

FOCUS = r"""
() => { const el = document.activeElement; if (!el || el === document.body) return null;
  window.__focusSeq = window.__focusSeq || new WeakMap(); window.__focusN = window.__focusN || 0;
  if (!window.__focusSeq.has(el)) window.__focusSeq.set(el, ++window.__focusN);
  const cs = getComputedStyle(el); const r = el.getBoundingClientRect();
  return { key: window.__focusSeq.get(el),
           el: el.tagName.toLowerCase() + (el.id ? "#" + el.id : "") + (el.className && typeof el.className === "string" ? "." + el.className.split(/\s+/)[0] : "") + (el.href ? "[" + el.getAttribute("href").slice(0, 30) + "]" : ""),
           outline: cs.outlineStyle !== "none" && parseFloat(cs.outlineWidth) >= 1, visible: r.width > 0 && r.height > 0 }; }
"""

MOTION = r"""
() => { const bad = [];
  document.querySelectorAll("*").forEach(el => { const cs = getComputedStyle(el);
    const t = cs.transitionDuration.split(",").some(d => parseFloat(d) > 0) && cs.transitionProperty !== "none";
    const a = cs.animationName !== "none";
    if (t || a) bad.push(el.tagName.toLowerCase() + "." + (typeof el.className === "string" ? el.className : "")); });
  return bad.slice(0, 10); }
"""


def build_variant(name: str, rec: dict, tmp: Path) -> Path:
    fixture = tmp / f"{name}.json"
    fixture.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    out = tmp / name / "site"
    out.parent.mkdir(parents=True, exist_ok=True)
    code = bd.main(["--fixture", str(fixture), "--out", str(out)])
    if code != 0:
        raise SystemExit(f"no se pudo construir la variante {name}")
    return out


def variants(tmp: Path) -> dict[str, Path]:
    base = json.loads(FIXTURE.read_text(encoding="utf-8"))
    pinned = lambda r: next(x for x in r["exchanges"] if x["operation"] == "Pinned")["response"]["data"]["user"]["pinnedItems"]["nodes"]
    repos = lambda r: [n for x in r["exchanges"] if x["operation"] == "Repos" for n in x["response"]["data"]["user"]["repositories"]["nodes"]]

    ci = copy.deepcopy(base)
    for node, concl in zip(pinned(ci), ("SUCCESS", "FAILURE", "SUCCESS")):
        node["defaultBranchRef"]["target"]["history"]["nodes"][0]["checkSuites"]["nodes"] = [
            {"status": "COMPLETED", "conclusion": concl, "workflowRun": {"databaseId": 1}}]

    hostile = copy.deepcopy(base)
    for node in pinned(hostile):
        node["description"] = HOSTILE
        meta = json.loads(node["portfolio"]["text"])
        meta.update(name=HOSTILE, description_en=HOSTILE, stack=[HOSTILE, "Python"])
        node["portfolio"]["text"] = json.dumps(meta)
    for r in repos(hostile):
        for c in r["defaultBranchRef"]["target"]["history"]["nodes"]:
            c["messageHeadline"] = HOSTILE
    return {n: build_variant(n, r, tmp) for n, r in (("normal", base), ("ci", ci), ("hostile", hostile))}


def serve(root: Path):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def open_page(browser, base, path, *, width=1440, js=True, reduce=False):
    ctx = browser.new_context(viewport={"width": width, "height": 900}, java_script_enabled=js,
                              reduced_motion="reduce" if reduce else "no-preference", locale="en-US")
    page = ctx.new_page()
    log = {"external": [], "console": [], "errors": []}
    page.add_init_script(INIT)
    page.on("request", lambda r: log["external"].append(r.url) if not r.url.startswith((base, "data:")) else None)
    page.on("console", lambda m: log["console"].append(m.text) if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: log["errors"].append(str(e)))
    page.goto(f"{base}{path}", wait_until="networkidle")
    page.evaluate("document.fonts.ready.then(() => true)")
    return ctx, page, log


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    OUT.mkdir(exist_ok=True)
    problems: list[str] = []
    report: dict = {}
    fail = lambda where, what: problems.append(f"{where}: {what}")

    with tempfile.TemporaryDirectory(prefix="audit-") as tmpdir, sync_playwright() as pw:
        sites = variants(Path(tmpdir))
        browser = pw.chromium.launch()
        for variant, root in sites.items():
            httpd, base = serve(root)
            widths = WIDTHS if variant == "normal" else (1440, 390)
            for width in widths:
                for lang in LANGS:
                    where = f"{variant} {width} {lang}"
                    ctx, page, log = open_page(browser, base, f"/?lang={lang}", width=width)
                    data = page.evaluate(PROBE, {"forbidden": FORBIDDEN})
                    csp = page.evaluate("window.__csp")
                    # 4. foco: recorrer con Tab
                    focus, seen = [], set()
                    for _ in range(80):
                        page.keyboard.press("Tab")
                        f = page.evaluate(FOCUS)
                        if not f or f["key"] in seen:
                            break
                        seen.add(f["key"])
                        focus.append(f)
                    pwned = page.evaluate("window.__pwned ?? null")
                    injected = page.evaluate("document.querySelectorAll('main img, main script, main b').length")
                    ctx.close()

                    report[where] = {**data, "csp": csp, **log, "focusables": len(focus)}
                    if log["external"]:
                        fail(where, f"peticiones externas {log['external']}")
                    if csp:
                        fail(where, f"violaciones de CSP {csp}")
                    if log["console"] or log["errors"]:
                        fail(where, f"consola {log['console'] + log['errors']}")
                    if data["names"]:
                        fail(where, f"nombres prohibidos {sorted(set(data['names']))}")
                    if data["contrast"]:
                        fail(where, f"contraste insuficiente {data['contrast'][:5]}")
                    if not all(f["outline"] and f["visible"] for f in focus):
                        fail(where, f"foco sin outline {[f['el'] for f in focus if not f['outline']]}")
                    if len(focus) < 8:
                        fail(where, f"solo {len(focus)} elementos enfocables")
                    lm = data["landmarks"]
                    if not (lm["banner"] and lm["main"] == 1 and lm["contentinfo"]) or data["h1"] != 1:
                        fail(where, f"estructura {lm} h1={data['h1']}")
                    if data["hscroll"]:
                        fail(where, f"scroll horizontal por {data.get('overflow')}")
                    if variant == "hostile" and (pwned is not None or injected):
                        fail(where, f"HTML de la API interpretado (pwned={pwned}, elementos={injected})")
                    print(f"{where:<18} foco {len(focus):>2} · contraste {'ok' if not data['contrast'] else len(data['contrast'])} · "
                          f"externas {len(log['external'])} · CSP {len(csp)}")

            if variant == "normal":
                # 6. movimiento reducido
                ctx, page, _ = open_page(browser, base, "/", reduce=True)
                page.mouse.wheel(0, 1500)
                page.wait_for_timeout(200)
                moving = page.evaluate(MOTION)
                ctx.close()
                if moving:
                    fail("reduced-motion", f"elementos con transición o animación {moving}")
                print(f"reduced-motion     {'ok' if not moving else moving}")

                # 7. sin JavaScript
                ctx, page, log = open_page(browser, base, "/?lang=es", js=False)
                text = page.inner_text("body")
                ctx.close()
                needed = ["Juan José Oviedo Varona", "Projects", "Activity", "Contact", "Send message",
                          "See all repositories on GitHub", "Automatically updated on"]
                missing = [t for t in needed if t not in text]
                if missing or log["external"]:
                    fail("sin JS", f"faltan {missing} · externas {log['external']}")
                print(f"sin JS             {'ok' if not missing else missing} (en inglés aunque pida ?lang=es)")

                # 9. 404
                ctx, page, log = open_page(browser, base, "/no/existe/404.html".replace("/no/existe", ""))
                csp = page.evaluate("window.__csp")
                ctx.close()
                if log["external"] or csp or log["errors"] or log["console"]:
                    fail("404", f"{log} csp={csp}")
                print(f"404                {'ok' if not (log['external'] or csp) else 'fallo'}")
            httpd.shutdown()
        browser.close()

    (OUT / "audit.json").write_text(json.dumps({"problems": problems, "report": report}, ensure_ascii=False, indent=2),
                                    encoding="utf-8")
    print()
    if problems:
        print(f"{len(problems)} problema(s):")
        for p in problems:
            print("  -", p)
        return 1
    print("Auditoría sin problemas. Informe: .screenshots/audit.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
