"""Verifica los PDF del CV como los leería un ATS (solo desarrollo).

Requisitos: python -m pip install -r requirements-dev.txt  (pypdf)

Uso (PowerShell, desde la raíz del repo):
    python scripts/dev/check_cv_pdf.py                       # _site/assets/cv/*.pdf
    python scripts/dev/check_cv_pdf.py .screenshots/cv       # otra carpeta
    python scripts/dev/check_cv_pdf.py --show                # imprime además el texto extraído (solo local)
    python scripts/dev/check_cv_pdf.py --data cv/cv.example.json .screenshots/cv

Los datos esperados salen de cv/cv.local.json (o cv/cv.example.json si no existe),
igual que en scripts/render_cv.py.

Para cada PDF (el idioma sale del nombre: …-EN.pdf / …-ES.pdf):
  1. Exactamente una página, tamaño Letter (o A4 si los datos lo piden).
  2. El texto extraído sigue el orden del documento: nombre → rol → contacto →
     títulos estándar en orden, cada uno en su propia línea → proyectos en el
     orden de los datos, cada uno antes de sus viñetas.
  3. Fuentes IBM Plex incrustadas; enlaces clicables (correo, GitHub, LinkedIn, repos).
  4. Avisa si queda algún [TODO …].
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
CV: dict = {}
HEADINGS = {
    "en": ["Summary", "Projects", "Skills", "Education", "Courses", "Languages"],
    "es": ["Perfil", "Proyectos", "Habilidades", "Formación", "Cursos", "Idiomas"],
}
SIZES = {"Letter": (612, 792), "A4": (595, 842)}


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def check(path: Path, show: bool) -> list[str]:
    lang = "es" if path.stem.upper().endswith("-ES") else "en"
    problems: list[str] = []
    reader = PdfReader(str(path))

    # 1. una página y tamaño
    if len(reader.pages) != 1:
        problems.append(f"{len(reader.pages)} páginas")
    page = reader.pages[0]
    w, h = round(float(page.mediabox.width)), round(float(page.mediabox.height))
    if (w, h) != SIZES[CV["paper"]]:
        problems.append(f"tamaño {w}x{h} pt, se esperaba {CV['paper']} {SIZES[CV['paper']]}")

    # 2. orden del texto
    text = page.extract_text()
    lines = [norm(l) for l in text.splitlines() if l.strip()]
    flat = norm(text)
    if show:
        print(f"--- {path.name} ---")
        print("\n".join(lines))
        print()

    def pos(needle: str) -> int:
        i = flat.find(norm(needle))
        if i < 0:
            problems.append(f"no aparece: {needle!r}")
        return i

    github_short = re.sub(r"^https?://(www\.)?", "", CV["contact"]["github"]).rstrip("/")
    sequence = [CV["name"], CV["role"][lang], CV["contact"]["email"], github_short]
    for h_ in HEADINGS[lang]:
        sequence.append(h_)
    order = [(s, pos(s)) for s in sequence]
    found = [(s, i) for s, i in order if i >= 0]
    if [s for s, _ in found] != [s for s, _ in sorted(found, key=lambda x: x[1])]:
        problems.append(f"orden incorrecto: {[s for s, _ in sorted(found, key=lambda x: x[1])]}")

    for h_ in HEADINGS[lang]:
        if h_ not in lines:
            problems.append(f"el título {h_!r} no está en una línea propia")

    # Proyectos: en orden, dentro de su sección y antes de sus viñetas
    start, end = pos(HEADINGS[lang][1]), pos(HEADINGS[lang][2])
    last = start
    for p in CV["projects"]:
        i = pos(p["name"])
        first_bullet = pos(p["bullets"][lang][0][:40])
        if not (last <= i < first_bullet < end):
            problems.append(f"proyecto fuera de orden: {p['name']}")
        last = max(last, first_bullet)
        if p["year"] not in flat[i:first_bullet]:
            problems.append(f"falta el año junto a {p['name']}")

    if "[TODO" in flat:
        print(f"AVISO {path.name}: quedan marcadores [TODO …]")

    # 3. fuentes y enlaces
    fonts = set()
    res = page.get("/Resources") or {}
    for f in (res.get("/Font") or {}).values():
        fonts.add(str(f.get_object().get("/BaseFont", "")))
    if not any("IBMPlexSans" in f for f in fonts) or not any("IBMPlexMono" in f for f in fonts):
        problems.append(f"fuentes inesperadas: {sorted(fonts)}")
    uris = set()
    for a in page.get("/Annots") or []:
        action = a.get_object().get("/A") or {}
        if action.get("/URI"):
            uris.add(str(action["/URI"]))
    needed = {f"mailto:{CV['contact']['email']}", CV["contact"]["github"], CV["contact"]["linkedin"],
              *(p["repo"] for p in CV["projects"])}
    missing = sorted(u for u in needed if u not in uris)
    if missing:
        problems.append(f"enlaces que faltan: {missing}")

    print(f"{path.name}: {len(reader.pages)} página · {w}x{h} pt · {len(lines)} líneas · "
          f"{len(uris)} enlaces · fuentes {sorted({re.sub(r'^/?[A-Z]{6}[+]', '', f) for f in fonts})}")
    return problems


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder", nargs="?", type=Path, default=ROOT / "_site" / "assets" / "cv")
    p.add_argument("--data", type=Path, help="Datos esperados (por defecto cv/cv.local.json o cv/cv.example.json).")
    p.add_argument("--show", action="store_true", help="Imprime el texto extraído de cada PDF.")
    args = p.parse_args(argv)
    local = ROOT / "cv" / "cv.local.json"
    data_file = args.data or (local if local.is_file() else ROOT / "cv" / "cv.example.json")
    CV.update(json.loads(data_file.read_text(encoding="utf-8")))
    print(f"Datos esperados: {data_file.name}")
    pdfs = sorted(args.folder.glob("Juan-Jose-Oviedo-CV-*.pdf"))
    if len(pdfs) != 2:
        print(f"ERROR: se esperaban 2 PDF en {args.folder}, hay {len(pdfs)}", file=sys.stderr)
        return 1
    failed = False
    for pdf in pdfs:
        problems = check(pdf, args.show)
        for pr in problems:
            print(f"  ✕ {pr}")
        failed |= bool(problems)
    print("Resultado:", "con problemas" if failed else "OK")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
