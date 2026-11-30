"""Genera los PDF del CV con Playwright (cv.mode = "auto").

Los datos reales nunca entran al repo:
  · en CI vienen del secret CV_DATA (--data-env CV_DATA);
  · en local, de cv/cv.local.json (ignorado por git) o, si no existe, de
    cv/cv.example.json (datos ficticios).

Uso (PowerShell, desde la raíz del repo; requiere requirements-cv.txt y
`python -m playwright install chromium`):
    python scripts/render_cv.py                                # → _site/assets/cv/
    python scripts/render_cv.py --data cv/cv.example.json --out .screenshots/cv
    python scripts/render_cv.py --data-env CV_DATA --out _site/assets/cv   # workflow

Pasos: valida los datos con scripts/cv_schema.py → copia la plantilla (cv/) y
las fuentes a una carpeta TEMPORAL → escribe ahí los datos como cv.local.json →
sirve esa carpeta en 127.0.0.1 → abre cv.html?lang=en|es, espera CV_READY y
exige una página, cero errores de consola, de CSP y de red → exporta con
page.pdf(preferCSSPageSize, printBackground). Solo si los dos idiomas salen
bien escribe los PDF en --out. Nunca imprime los datos: los errores dicen la
ruta del campo o el tipo de fallo (con --verbose, el detalle de la consola).
"""
from __future__ import annotations

import argparse
import functools
import http.server
import os
import re
import shutil
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from cv_schema import CVError, parse_cv  # noqa: E402

CV_DIR = ROOT / "cv"
FONTS = ROOT / "site" / "assets" / "fonts"
TEMPLATE = ("cv.html", "cv.css", "cv-a4.css", "cv.js")
DEFAULT_OUT = ROOT / "_site" / "assets" / "cv"
FILES = {"en": "Juan-Jose-Oviedo-CV-EN.pdf", "es": "Juan-Jose-Oviedo-CV-ES.pdf"}

INIT = """window.__csp = [];
document.addEventListener("securitypolicyviolation", e => window.__csp.push(e.violatedDirective));"""


class RenderError(Exception):
    pass


def load_data(data_file: Path | None, data_env: str | None) -> tuple[str, str]:
    """Devuelve (texto JSON, descripción de la fuente SIN contenido)."""
    if data_env:
        text = os.environ.get(data_env)
        if not text:
            raise RenderError(f"falta la variable {data_env} (secret CV_DATA en Actions).")
        return text, f"variable {data_env}"
    if data_file is None:
        local = CV_DIR / "cv.local.json"
        data_file = local if local.is_file() else CV_DIR / "cv.example.json"
    try:
        return data_file.read_text(encoding="utf-8"), data_file.name
    except OSError as e:
        raise RenderError(f"no se pudo leer {data_file.name} ({type(e).__name__}).") from None


def prepare(tmp: Path, text: str) -> None:
    """Plantilla + fuentes + datos en la carpeta temporal (misma estructura relativa)."""
    (tmp / "cv").mkdir()
    for name in TEMPLATE:
        shutil.copy2(CV_DIR / name, tmp / "cv" / name)
    (tmp / "cv" / "cv.local.json").write_text(text, encoding="utf-8")
    fonts = tmp / "site" / "assets" / "fonts"
    fonts.mkdir(parents=True)
    for f in FONTS.glob("*.woff2"):
        shutil.copy2(f, fonts / f.name)


def serve(root: Path):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def pdf_page_count(data: bytes) -> int:
    """Cuenta los objetos /Type /Page (no /Pages) del PDF de Chromium."""
    return len(re.findall(rb"/Type\s*/Page(?![s\w])", data))


def render_pdfs(root: Path, verbose: bool = False) -> dict[str, bytes]:
    from playwright.sync_api import sync_playwright

    httpd, base = serve(root)
    pdfs: dict[str, bytes] = {}
    problems: list[str] = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for lang in FILES:
                ctx = browser.new_context(locale="en-US")
                page = ctx.new_page()
                log: list[str] = []
                page.add_init_script(INIT)
                page.on("console", lambda m: log.append(m.text) if m.type in ("error", "warning") else None)
                page.on("pageerror", lambda e: log.append(str(e)))
                page.on("requestfailed", lambda r: log.append(f"petición fallida {r.url.rsplit('/', 1)[-1]}"))
                page.on("request", lambda r: log.append("petición externa") if not r.url.startswith(base) else None)
                page.goto(f"{base}/cv/cv.html?lang={lang}", wait_until="networkidle")
                page.wait_for_function("window.CV_READY === true || window.CV_ERROR !== undefined", timeout=20000)
                if page.evaluate("window.CV_READY !== true"):
                    problems.append(f"{lang}: la plantilla no pudo cargar los datos")
                    ctx.close()
                    continue
                if page.get_attribute("#sheet", "data-fits") != "true":
                    problems.append(f"{lang}: no cabe en una página ({page.inner_text('#fit').strip()})")
                csp = page.evaluate("window.__csp")
                if csp:
                    problems.append(f"{lang}: violaciones de CSP {csp}")
                if log:
                    problems.append(f"{lang}: {len(log)} error(es) de consola o red"
                                    + (f": {log}" if verbose else " (detalle con --verbose)"))
                pdf = page.pdf(prefer_css_page_size=True, print_background=True)
                ctx.close()
                if pdf_page_count(pdf) != 1:
                    problems.append(f"{lang}: el PDF tiene {pdf_page_count(pdf)} páginas")
                pdfs[lang] = pdf
            browser.close()
    finally:
        httpd.shutdown()
    if problems:
        raise RenderError("; ".join(problems))
    return pdfs


def render(out_dir: Path, data_file: Path | None = None, data_env: str | None = None,
           verbose: bool = False) -> tuple[str, dict[str, Path]]:
    text, source = load_data(data_file, data_env)
    try:
        parse_cv(text)
    except CVError as e:
        raise RenderError(f"los datos de {source} no pasan la validación: {'; '.join(e.problems)}") from None
    with tempfile.TemporaryDirectory(prefix="cv-render-") as tmp:
        prepare(Path(tmp), text)
        pdfs = render_pdfs(Path(tmp), verbose)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = {}
    for lang, pdf in pdfs.items():
        path = out_dir / FILES[lang]
        path.write_bytes(pdf)
        written[lang] = path
    return source, written


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = p.add_mutually_exclusive_group()
    src.add_argument("--data", type=Path, help="Archivo de datos (por defecto cv/cv.local.json o cv/cv.example.json).")
    src.add_argument("--data-env", metavar="VAR", help="Variable de entorno con los datos (CI: CV_DATA).")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Carpeta de salida (por defecto: _site/assets/cv/).")
    p.add_argument("--verbose", action="store_true", help="Muestra el detalle de los errores de consola (solo local).")
    args = p.parse_args(argv)
    try:
        source, written = render(args.out, args.data, args.data_env, args.verbose)
    except RenderError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(f"Datos: {source}")
    for lang, path in written.items():
        print(f"OK {lang}: {path.name} → {path.parent} (1 página)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
