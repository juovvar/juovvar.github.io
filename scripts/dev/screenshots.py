"""Compara el sitio construido con el mockup aprobado (solo desarrollo).

Requisitos (no los instala el workflow):
    python -m pip install -r requirements-dev.txt
    python -m playwright install chromium

Uso (PowerShell, desde la raíz del repo):
    python scripts/build_data.py --data tests/fixtures/data.mockup.json
    python scripts/dev/screenshots.py

Hace, para 1440/768/390 px y EN/ES:
  1. Captura de página completa del mockup (panel de revisión oculto) y de _site/.
  2. Diferencia de píxeles entre ambas (imagen de diferencias + porcentaje).
  3. Medición de la retícula: cada borde vertical de .cells/.grid12 debe caer
     en una marca de la regla (tolerancia 0,5 px).
Todo se guarda en .screenshots/ (ignorada por git); abre .screenshots/index.html.
"""
from __future__ import annotations

import base64
import functools
import http.server
import json
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / ".screenshots"
WIDTHS = (1440, 768, 390)
LANGS = ("en", "es")
TOLERANCE = 0.5

PAGES = {
    "mockup": "/docs/design/index.mockup.html",
    "site": "/_site/index.html",
}

# Mide los bordes verticales de la retícula respecto a las marcas de la regla.
GRID_PROBE = r"""
(tol) => {
  const ruler = document.getElementById("ruler");
  const r = ruler.getBoundingClientRect();
  const cols = parseInt(getComputedStyle(document.documentElement).getPropertyValue("--ruler-cols"), 10);
  const step = ruler.clientWidth / cols;
  const marks = Array.from({ length: cols + 1 }, (_, k) => r.left + k * step);
  const near = x => Math.min(...marks.map(m => Math.abs(m - x)));
  const bad = [];
  let checked = 0;
  const describe = el => el.tagName.toLowerCase() + (el.id ? "#" + el.id : "") +
    (el.className && typeof el.className === "string" ? "." + el.className.trim().split(/\s+/).join(".") : "");
  const check = (el, x, edge) => {
    checked++;
    const d = near(x);
    if (d > tol) bad.push({ el: describe(el), parent: describe(el.parentElement), edge, x: +x.toFixed(2), off: +d.toFixed(2) });
  };
  document.querySelectorAll(".cells > *").forEach(el => {
    if (!el.offsetParent) return;
    const b = el.getBoundingClientRect();
    check(el, b.left, "left");
    check(el, b.right, "right");
  });
  document.querySelectorAll(".grid12 > *").forEach(el => {
    if (!el.offsetParent || el.classList.contains("hp")) return;
    // En .log__row las celdas llevan padding; el borde de la columna es su caja.
    check(el, el.getBoundingClientRect().left, "left");
  });
  return { cols, step: +step.toFixed(3), checked, bad };
}
"""

DIFF_PAGE = r"""
async ([a, b]) => {
  const load = src => new Promise((ok, ko) => { const i = new Image(); i.onload = () => ok(i); i.onerror = ko; i.src = src; });
  const [ia, ib] = await Promise.all([load(a), load(b)]);
  const w = Math.max(ia.width, ib.width), h = Math.max(ia.height, ib.height);
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  const x = c.getContext("2d");
  const px = img => { x.clearRect(0, 0, w, h); x.fillStyle = "#000"; x.fillRect(0, 0, w, h); x.drawImage(img, 0, 0); return x.getImageData(0, 0, w, h).data; };
  const da = px(ia), db = px(ib);
  const out = x.createImageData(w, h);
  let diff = 0;
  for (let i = 0; i < da.length; i += 4) {
    const d = Math.abs(da[i] - db[i]) + Math.abs(da[i+1] - db[i+1]) + Math.abs(da[i+2] - db[i+2]);
    const hit = d > 24;
    if (hit) diff++;
    out.data[i] = hit ? 226 : da[i] * 0.25; out.data[i+1] = hit ? 117 : da[i+1] * 0.25; out.data[i+2] = hit ? 110 : da[i+2] * 0.25; out.data[i+3] = 255;
  }
  x.putImageData(out, 0, 0);
  return { percent: +(100 * diff / (w * h)).toFixed(3), sameSize: ia.width === ib.width && ia.height === ib.height,
           sizes: [[ia.width, ia.height], [ib.width, ib.height]], png: c.toDataURL("image/png") };
}
"""


def serve(root: Path):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    handler = functools.partial(Quiet, directory=str(root))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def data_url(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not (ROOT / "_site" / "index.html").is_file():
        print("Falta _site/. Ejecuta antes: python scripts/build_data.py --data tests/fixtures/data.mockup.json", file=sys.stderr)
        return 1
    OUT.mkdir(exist_ok=True)
    httpd = serve(ROOT)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    report = []
    external = set()

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width in WIDTHS:
            for lang in LANGS:
                shots = {}
                grids = {}
                for name, path in PAGES.items():
                    ctx = browser.new_context(viewport={"width": width, "height": 900}, reduced_motion="reduce",
                                              locale="en-US", timezone_id="America/Bogota")
                    page = ctx.new_page()
                    if name == "site":
                        page.on("request", lambda req: external.add(req.url) if not req.url.startswith(base) else None)
                    page.goto(f"{base}{path}?lang={lang}", wait_until="networkidle")
                    if name == "mockup":
                        page.add_style_tag(content=".rp{display:none!important}")
                    page.evaluate("document.fonts.ready.then(() => true)")
                    page.wait_for_timeout(300)
                    file = OUT / f"{width}-{lang}-{name}.png"
                    page.screenshot(path=str(file), full_page=True)
                    shots[name] = file
                    grids[name] = page.evaluate(GRID_PROBE, TOLERANCE)
                    ctx.close()

                ctx = browser.new_context()
                page = ctx.new_page()
                page.goto(f"{base}/_site/robots.txt")   # página del mismo origen para el lienzo
                diff = page.evaluate(DIFF_PAGE, [data_url(shots["mockup"]), data_url(shots["site"])])
                ctx.close()
                diff_file = OUT / f"{width}-{lang}-diff.png"
                diff_file.write_bytes(base64.b64decode(diff.pop("png").split(",", 1)[1]))
                report.append({"width": width, "lang": lang, "diff": diff, "grid": grids})
                g = grids["site"]
                print(f"{width:>4} {lang}: diff {diff['percent']:>6}% (tamaños {diff['sizes']}) · "
                      f"retícula site {g['checked'] - len(g['bad'])}/{g['checked']} en marca"
                      f" · mockup {grids['mockup']['checked'] - len(grids['mockup']['bad'])}/{grids['mockup']['checked']}")
                for b in g["bad"][:8]:
                    print(f"      fuera de marca: {b}")
        browser.close()
    httpd.shutdown()

    (OUT / "report.json").write_text(json.dumps({"report": report, "externalRequestsFromSite": sorted(external)}, indent=2), encoding="utf-8")
    rows = "".join(
        f"<h2>{r['width']} px · {r['lang'].upper()} · diferencia {r['diff']['percent']} %</h2>"
        f"<div class='row'><figure><figcaption>Mockup</figcaption><img src='{r['width']}-{r['lang']}-mockup.png'></figure>"
        f"<figure><figcaption>_site</figcaption><img src='{r['width']}-{r['lang']}-site.png'></figure>"
        f"<figure><figcaption>Diferencias</figcaption><img src='{r['width']}-{r['lang']}-diff.png'></figure></div>"
        for r in report)
    (OUT / "index.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>Mockup vs _site</title><style>"
        "body{font:14px system-ui;background:#111;color:#ddd;margin:16px}.row{display:flex;gap:12px;align-items:flex-start}"
        "figure{margin:0;flex:1;min-width:0}img{width:100%;border:1px solid #444}</style>" + rows, encoding="utf-8")
    print(f"Peticiones externas desde _site: {sorted(external) or 'ninguna'}")
    print(f"Abre {OUT / 'index.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
