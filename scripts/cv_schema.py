"""Esquema de los datos del CV (cv/cv.local.json en local, secret CV_DATA en CI).

Los errores nombran SOLO la ruta del campo (p. ej. "projects[1].bullets.es"),
nunca el valor: estos mensajes pueden acabar en el log público de Actions.

Uso (PowerShell, desde la raíz del repo):
    python scripts/cv_schema.py cv/cv.local.json             # valida
    python scripts/cv_schema.py cv/cv.local.json --minify    # valida e imprime en una línea (ASCII)
    python scripts/cv_schema.py cv/cv.local.json --minify | Set-Clipboard
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

LANGS = ("en", "es")
PAPERS = ("Letter", "A4")
COURSE_STATUS = ("inProgress", "done")
MAX_PROJECTS = 4
BULLETS_PER_PROJECT = 2

_YEAR = re.compile(r"^(\d{4}|\[TODO[^\]]*\])$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_URL = re.compile(r"^https://[^\s\"'<>]+$")


class CVError(Exception):
    """Datos del CV inválidos. `problems` es una lista de "ruta: motivo" sin valores."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("datos del CV inválidos: " + "; ".join(problems))


def parse_cv(text: str | None) -> dict:
    """JSON → dict validado. El mensaje de un JSON roto da línea y columna, no contenido."""
    if text is None or not text.strip():
        raise CVError(["(raíz): vacío o no definido"])
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise CVError([f"(raíz): no es JSON válido (línea {e.lineno}, columna {e.colno})"]) from None
    validate_cv(data)
    return data


def validate_cv(data) -> None:
    p: list[str] = []

    def keys(obj, path, required, optional=()):
        if not isinstance(obj, dict):
            p.append(f"{path or '(raíz)'}: debe ser un objeto")
            return False
        for k in required:
            if k not in obj:
                p.append(f"{path + '.' if path else ''}{k}: falta")
        for k in obj:
            if k not in required and k not in optional:
                p.append(f"{path + '.' if path else ''}{k}: clave desconocida")
        return True

    def text(v, path):
        if not isinstance(v, str) or not v.strip():
            p.append(f"{path}: debe ser texto no vacío")

    def loc(v, path):
        if keys(v, path, LANGS):
            for lang in LANGS:
                if lang in v:
                    text(v[lang], f"{path}.{lang}")

    def url(v, path, nullable=False):
        if v is None and nullable:
            return
        if not isinstance(v, str) or not _URL.match(v):
            p.append(f"{path}: debe ser una URL https")

    def year(v, path):
        if not isinstance(v, str) or not _YEAR.match(v):
            p.append(f"{path}: debe ser un año de 4 dígitos o [TODO …]")

    def str_list(v, path, min_len=1):
        if not isinstance(v, list) or len(v) < min_len:
            p.append(f"{path}: debe ser una lista con al menos {min_len} elemento(s)")
            return
        for i, x in enumerate(v):
            text(x, f"{path}[{i}]")

    def obj_list(v, path, min_len, max_len=None):
        if not isinstance(v, list) or len(v) < min_len or (max_len is not None and len(v) > max_len):
            rng = f"entre {min_len} y {max_len}" if max_len else f"al menos {min_len}"
            p.append(f"{path}: debe ser una lista con {rng} elemento(s)")
            return []
        return list(enumerate(v))

    top = ("paper", "name", "role", "contact", "summary", "projects", "skills", "education", "courses",
           "spokenLanguages")
    if not keys(data, "", top):
        raise CVError(p)

    if "paper" in data and data["paper"] not in PAPERS:
        p.append(f"paper: debe ser uno de {list(PAPERS)}")
    if "name" in data:
        text(data["name"], "name")
    for k in ("role", "summary"):
        if k in data:
            loc(data[k], k)

    c = data.get("contact")
    if c is not None and keys(c, "contact", ("location", "email", "web", "github", "linkedin")):
        if "location" in c:
            text(c["location"], "contact.location")
        if "email" in c and (not isinstance(c["email"], str) or not _EMAIL.match(c["email"])):
            p.append("contact.email: debe ser un correo válido")
        for k in ("web", "github", "linkedin"):
            if k in c:
                url(c[k], f"contact.{k}")

    for i, pr in obj_list(data.get("projects"), "projects", 1, MAX_PROJECTS) if "projects" in data else []:
        path = f"projects[{i}]"
        if not keys(pr, path, ("name", "year", "stack", "repo", "demo", "bullets")):
            continue
        if "name" in pr:
            text(pr["name"], f"{path}.name")
        if "year" in pr:
            year(pr["year"], f"{path}.year")
        if "stack" in pr:
            str_list(pr["stack"], f"{path}.stack")
        if "repo" in pr:
            url(pr["repo"], f"{path}.repo")
        if "demo" in pr:
            url(pr["demo"], f"{path}.demo", nullable=True)
        b = pr.get("bullets")
        if b is not None and keys(b, f"{path}.bullets", LANGS):
            for lang in LANGS:
                if lang in b:
                    if not isinstance(b[lang], list) or len(b[lang]) != BULLETS_PER_PROJECT:
                        p.append(f"{path}.bullets.{lang}: debe tener exactamente {BULLETS_PER_PROJECT} viñetas")
                    else:
                        for j, x in enumerate(b[lang]):
                            text(x, f"{path}.bullets.{lang}[{j}]")

    s = data.get("skills")
    if s is not None and keys(s, "skills", ("languages", "databases", "tools")):
        for k in ("languages", "databases", "tools"):
            if k in s:
                str_list(s[k], f"skills.{k}")

    for i, e in obj_list(data.get("education"), "education", 1) if "education" in data else []:
        path = f"education[{i}]"
        if keys(e, path, ("degree", "school", "place", "dates")):
            if "degree" in e:
                loc(e["degree"], f"{path}.degree")
            for k in ("school", "place", "dates"):
                if k in e:
                    text(e[k], f"{path}.{k}")

    for i, co in obj_list(data.get("courses"), "courses", 0) if "courses" in data else []:
        path = f"courses[{i}]"
        if keys(co, path, ("name", "provider"), ("status", "year")):
            for k in ("name", "provider"):
                if k in co:
                    text(co[k], f"{path}.{k}")
            if "status" in co and co["status"] not in COURSE_STATUS:
                p.append(f"{path}.status: debe ser uno de {list(COURSE_STATUS)}")
            if "year" in co:
                year(co["year"], f"{path}.year")

    for i, sl in obj_list(data.get("spokenLanguages"), "spokenLanguages", 1) if "spokenLanguages" in data else []:
        path = f"spokenLanguages[{i}]"
        if keys(sl, path, ("name", "level")):
            for k in ("name", "level"):
                if k in sl:
                    loc(sl[k], f"{path}.{k}")

    if p:
        raise CVError(p)


def minify(data: dict) -> str:
    """Una línea, solo ASCII (los acentos van como \\uXXXX): segura para pegar en un secret."""
    return json.dumps(data, ensure_ascii=True, separators=(",", ":"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", type=Path)
    ap.add_argument("--minify", action="store_true", help="Si es válido, imprime el JSON en una línea (ASCII).")
    args = ap.parse_args(argv)
    try:
        data = parse_cv(args.file.read_text(encoding="utf-8"))
    except OSError as e:
        print(f"ERROR: no se pudo leer {args.file.name} ({type(e).__name__})", file=sys.stderr)
        return 1
    except CVError as e:
        print(f"ERROR: {args.file.name} no pasa la validación:", file=sys.stderr)
        for pr in e.problems:
            print(f"  - {pr}", file=sys.stderr)
        return 1
    if args.minify:
        sys.stdout.write(minify(data) + "\n")
    else:
        print(f"OK: {args.file.name} pasa la validación.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
