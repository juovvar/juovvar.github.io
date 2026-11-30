"""Construye _site/ a partir de site/ y de los datos del portafolio.

Flujo completo (producción, fase 3):
    SITE_CONFIG (validado) → API GraphQL de GitHub → datos → _site/

Estado actual (fase 2): solo el ensamblado. Los datos se leen de un JSON
que ya tiene la forma final (--data), útil para desarrollar el front:

    python scripts/build_data.py --data tests/fixtures/data.mockup.json
    python -m http.server -d _site

El ensamblado nunca deja un _site/ a medias: se construye en una carpeta
temporal y solo al final reemplaza al anterior. Si algo falla, el script
termina con código distinto de 0 y _site/ no cambia.
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SITE = ROOT / "site"
DEFAULT_OUT = ROOT / "_site"

CV_FILES = ("Juan-Jose-Oviedo-CV-EN.pdf", "Juan-Jose-Oviedo-CV-ES.pdf")
CV_MODES = ("off", "manual", "auto")
HIDEABLE_SECTIONS = ("activity", "contact")
# Configuración por defecto SOLO para desarrollo local (--data / --fixture).
DEV_CONFIG = {"hiddenRepos": [], "sections": {"activity": True, "contact": True}, "cv": {"mode": "manual"}}

MONTHS_EN = ("January", "February", "March", "April", "May", "June", "July",
             "August", "September", "October", "November", "December")


class BuildError(Exception):
    """Error que detiene el build (y, por lo tanto, el despliegue)."""


# ---------------------------------------------------------------------------
# SITE_CONFIG
# ---------------------------------------------------------------------------
def load_config(raw: str | None) -> dict:
    """Valida SITE_CONFIG de forma estricta. Cualquier desviación es un error.

    Forma exacta:
        {"hiddenRepos": ["repo", ...],
         "sections": {"activity": bool, "contact": bool},
         "cv": {"mode": "off" | "manual" | "auto"}}
    """
    if raw is None or not raw.strip():
        raise BuildError("SITE_CONFIG está vacío o no está definido.")
    try:
        cfg = json.loads(raw)
    except json.JSONDecodeError as e:
        raise BuildError(f"SITE_CONFIG no es JSON válido: {e}") from None

    def expect_keys(obj, keys, where):
        if not isinstance(obj, dict):
            raise BuildError(f"SITE_CONFIG{where} debe ser un objeto.")
        missing = [k for k in keys if k not in obj]
        extra = [k for k in obj if k not in keys]
        if missing:
            raise BuildError(f"SITE_CONFIG{where}: faltan claves {missing}.")
        if extra:
            raise BuildError(f"SITE_CONFIG{where}: claves desconocidas {extra}.")

    expect_keys(cfg, ("hiddenRepos", "sections", "cv"), "")
    hidden = cfg["hiddenRepos"]
    if not isinstance(hidden, list) or not all(isinstance(x, str) and x.strip() for x in hidden):
        raise BuildError("SITE_CONFIG.hiddenRepos debe ser una lista de nombres de repo.")
    expect_keys(cfg["sections"], HIDEABLE_SECTIONS, ".sections")
    for k, v in cfg["sections"].items():
        if not isinstance(v, bool):
            raise BuildError(f"SITE_CONFIG.sections.{k} debe ser true o false.")
    expect_keys(cfg["cv"], ("mode",), ".cv")
    if cfg["cv"]["mode"] not in CV_MODES:
        raise BuildError(f"SITE_CONFIG.cv.mode debe ser uno de {list(CV_MODES)}.")
    return cfg


# ---------------------------------------------------------------------------
# Ensamblado de _site/
# ---------------------------------------------------------------------------
def finalize_data(data: dict, config: dict) -> dict:
    """Añade al objeto de datos los campos que dependen de SITE_CONFIG."""
    out = dict(data)
    out["sections"] = {k: config["sections"][k] for k in HIDEABLE_SECTIONS}
    out["cv"] = {"enabled": config["cv"]["mode"] != "off"}
    return out


def script_json(data: dict) -> str:
    """JSON seguro dentro de <script type="application/json">."""
    s = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return s.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def long_date_en(iso: str) -> str:
    d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return f"{MONTHS_EN[d.month - 1]} {d.day}, {d.year}"


def _remove_block(html: str, name: str) -> str:
    pattern = re.compile(rf"[ \t]*<!-- build:{re.escape(name)} -->.*?<!-- /build:{re.escape(name)} -->[ \t]*\n?", re.S)
    html, n = pattern.subn("", html)
    if n != 1:
        raise BuildError(f"index.html: no se encontró el bloque build:{name}.")
    return html


def render_index(html: str, data: dict, config: dict, web3forms_key: str) -> str:
    """Rellena el HTML estático (versión sin JS) y quita lo desactivado."""
    if config["cv"]["mode"] == "off":
        html = _remove_block(html, "cv")
    for section in HIDEABLE_SECTIONS:
        if not config["sections"][section]:
            html = _remove_block(html, f"section:{section}")
    # Quitar los marcadores de build que queden
    html = re.sub(r"[ \t]*<!-- /?build:[\w:]+ -->[ \t]*\n?", "", html)

    # Renumerar las secciones visibles: 01, 02, …
    counter = iter(range(1, 100))
    html = re.sub(r'(<span class="section__num" aria-hidden="true">)\d+(</span>)',
                  lambda m: f"{m.group(1)}{next(counter):02d}{m.group(2)}", html)

    generated = data["generatedAt"]
    replacements = {
        "%%REV_ISO%%": generated,
        "%%REV_DATE%%": generated[:10],
        "%%FOOTER_DATE%%": long_date_en(generated),
        "%%WEB3FORMS_KEY%%": html_lib.escape(web3forms_key, quote=True),
        "%%PORTFOLIO_DATA%%": script_json(data),
    }
    for token, value in replacements.items():
        # El marcador de la clave desaparece si la sección de contacto está oculta.
        if token not in html and token != "%%WEB3FORMS_KEY%%":
            raise BuildError(f"index.html: falta el marcador {token}.")
        html = html.replace(token, value)
    if re.search(r"%%[A-Z0-9_]+%%", html):
        raise BuildError("index.html: quedaron marcadores sin reemplazar.")
    return html


def assemble(site_dir: Path, out_dir: Path, data: dict, config: dict, *, web3forms_key: str = "", strict: bool) -> None:
    """Copia site/ → out_dir/ de forma atómica e inyecta los datos."""
    cv_on = config["cv"]["mode"] != "off"
    contact_on = config["sections"]["contact"]

    if contact_on and not web3forms_key:
        msg = "WEB3FORMS_KEY no está definida: el formulario no podrá enviar."
        if strict:
            raise BuildError(msg)
        print(f"AVISO: {msg}", file=sys.stderr)

    if cv_on:
        missing = [f for f in CV_FILES if not (site_dir / "assets" / "cv" / f).is_file()]
        if missing:
            msg = f"cv.mode={config['cv']['mode']} pero faltan los PDF en site/assets/cv/: {missing}"
            if strict:
                raise BuildError(msg)
            print(f"AVISO: {msg}", file=sys.stderr)

    data = finalize_data(data, config)
    out_dir = out_dir.resolve()
    tmp = Path(tempfile.mkdtemp(prefix="_site.tmp-", dir=out_dir.parent))
    try:
        def ignore(dirpath, names):
            skip = {n for n in names if n == ".gitkeep"}
            if not cv_on and Path(dirpath).resolve() == (site_dir / "assets").resolve():
                skip.add("cv")
            return skip

        shutil.copytree(site_dir, tmp, ignore=ignore, dirs_exist_ok=True)
        index = tmp / "index.html"
        index.write_text(render_index(index.read_text(encoding="utf-8"), data, config, web3forms_key),
                         encoding="utf-8", newline="\n")
        if out_dir.exists():
            shutil.rmtree(out_dir)
        tmp.rename(out_dir)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", type=Path, help="JSON con los datos ya transformados (desarrollo del front).")
    p.add_argument("--config", type=Path, help="Archivo con SITE_CONFIG (desarrollo); si no, la variable de entorno.")
    p.add_argument("--site", type=Path, default=DEFAULT_SITE, help="Carpeta fuente (por defecto: site/).")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Carpeta de salida (por defecto: _site/).")
    return p.parse_args(argv)


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):   # consola de Windows: mensajes en UTF-8
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args(argv)
    try:
        if args.config:
            config = load_config(args.config.read_text(encoding="utf-8"))
        elif os.environ.get("SITE_CONFIG"):
            config = load_config(os.environ["SITE_CONFIG"])
        elif args.data:
            config = DEV_CONFIG
        else:
            config = load_config(os.environ.get("SITE_CONFIG"))

        if not args.data:
            raise BuildError("Fase 2: por ahora solo está disponible --data <archivo>.")
        data = json.loads(args.data.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or "generatedAt" not in data:
            raise BuildError(f"{args.data}: no tiene la forma de los datos del portafolio.")

        assemble(args.site, args.out, data, config,
                 web3forms_key=os.environ.get("WEB3FORMS_KEY", ""), strict=False)
    except BuildError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(f"OK: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
