"""Pruebas del CV fuera del repo (cv.mode off | auto). Sin red ni navegador.

- El esquema (scripts/cv_schema.py) acepta el ejemplo y rechaza variantes inválidas
  sin revelar valores en los mensajes.
- cv/cv.example.json no contiene datos reales.
- "off" no publica nada del CV; "auto" exige CV_DATA válido en CI y nunca copia
  PDF desde site/.
- render_cv.py valida antes de abrir el navegador y no imprime datos.
"""
from __future__ import annotations

import copy
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_data as bd  # noqa: E402
import cv_schema  # noqa: E402
import render_cv  # noqa: E402

EXAMPLE_PATH = ROOT / "cv" / "cv.example.json"
LOCAL_PATH = ROOT / "cv" / "cv.local.json"
EXAMPLE = json.loads(EXAMPLE_PATH.read_text(encoding="utf-8"))
FIXTURE = ROOT / "tests" / "fixtures" / "github_api.json"
SECRET = "VALOR-SECRETO-QUE-NO-DEBE-APARECER"


@pytest.fixture
def cv():
    return copy.deepcopy(EXAMPLE)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for var in ("SITE_CONFIG", "WEB3FORMS_KEY", "GITHUB_TOKEN", "CV_DATA", "GITHUB_OUTPUT", "GITHUB_REPOSITORY_OWNER"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(bd.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("red")))


def site_config(mode, **over):
    cfg = {"hiddenRepos": [], "sections": {"activity": True, "contact": True}, "cv": {"mode": mode}}
    cfg.update(over)
    return json.dumps(cfg)


# ---------------------------------------------------------------------------
# Esquema
# ---------------------------------------------------------------------------
def test_example_is_valid():
    cv_schema.validate_cv(EXAMPLE)


def test_local_file_is_valid_if_present():
    if not LOCAL_PATH.is_file():
        pytest.skip("cv/cv.local.json no existe (normal en CI)")
    try:
        cv_schema.parse_cv(LOCAL_PATH.read_text(encoding="utf-8"))
    except cv_schema.CVError as e:            # solo rutas, nunca valores
        pytest.fail(f"cv.local.json no pasa la validación: {e.problems}")


def _break(cv, path, value):
    obj = cv
    for k in path[:-1]:
        obj = obj[k]
    if value is _DELETE:
        del obj[path[-1]]
    else:
        obj[path[-1]] = value


_DELETE = object()


@pytest.mark.parametrize("path, value, expected", [
    (("paper",), "Legal", "paper"),
    (("name",), "", "name"),
    (("role",), {"en": SECRET}, "role.es"),
    (("summary", "es"), 3, "summary.es"),
    (("contact", "email"), SECRET, "contact.email"),
    (("contact", "github"), "http://" + SECRET, "contact.github"),
    (("contact", "phone"), SECRET, "contact.phone"),
    (("projects",), [], "projects"),
    (("projects", 0, "year"), SECRET, "projects[0].year"),
    (("projects", 0, "demo"), "javascript:" + SECRET, "projects[0].demo"),
    (("projects", 0, "bullets", "es"), [SECRET], "projects[0].bullets.es"),
    (("projects", 1, "stack"), [], "projects[1].stack"),
    (("skills", "tools"), SECRET, "skills.tools"),
    (("education", 0, "school"), _DELETE, "education[0].school"),
    (("courses", 0, "status"), SECRET, "courses[0].status"),
    (("courses", 1, "secret"), SECRET, "courses[1].secret"),
    (("spokenLanguages", 1, "level"), SECRET, "spokenLanguages[1].level"),
])
def test_invalid_cv_reports_path_without_value(cv, path, value, expected):
    _break(cv, path, value)
    with pytest.raises(cv_schema.CVError) as e:
        cv_schema.validate_cv(cv)
    assert any(p.startswith(expected) for p in e.value.problems), e.value.problems
    assert SECRET not in str(e.value) and SECRET not in repr(e.value.problems)


def test_too_many_projects(cv):
    cv["projects"] = cv["projects"] * 3
    with pytest.raises(cv_schema.CVError, match="projects"):
        cv_schema.validate_cv(cv)


@pytest.mark.parametrize("text", [None, "", "   ", '{"name": "' + SECRET, "[]"])
def test_parse_cv_rejects_without_revealing(text):
    with pytest.raises(cv_schema.CVError) as e:
        cv_schema.parse_cv(text)
    assert SECRET not in str(e.value)


def test_optional_course_fields(cv):
    cv["courses"] = [{"name": "X", "provider": "Y"}]
    cv_schema.validate_cv(cv)
    cv["courses"] = []
    cv_schema.validate_cv(cv)


def test_year_may_be_todo(cv):
    cv["projects"][0]["year"] = "[TODO año]"
    cv_schema.validate_cv(cv)


def test_minify_is_one_ascii_line(cv):
    out = cv_schema.minify(cv)
    assert "\n" not in out and out.isascii()
    assert json.loads(out) == cv


def test_cli_minify_validates_first(tmp_path, capsys, cv):
    good = tmp_path / "good.json"
    good.write_text(json.dumps(cv, ensure_ascii=False), encoding="utf-8")
    assert cv_schema.main([str(good), "--minify"]) == 0
    assert json.loads(capsys.readouterr().out) == cv
    cv["contact"]["email"] = SECRET
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(cv), encoding="utf-8")
    assert cv_schema.main([str(bad), "--minify"]) == 1
    out = capsys.readouterr()
    assert out.out == "" and "contact.email" in out.err and SECRET not in out.err


# ---------------------------------------------------------------------------
# El ejemplo no contiene datos reales
# ---------------------------------------------------------------------------
# Identificadores reales que ya son públicos en el sitio (no hace falta esconderlos
# aquí, pero no deben estar en el ejemplo). Los datos que SOLO están en el CV no se
# escriben en el repo: se comparan contra cv/cv.local.json cuando existe.
PUBLIC_IDENTIFIERS = ["juovvar", "oviedo", "juanjoseoviedovarona", "popayán", "cauca", "bitácora", "trazabilidad",
                      "simulador", "biblioteca-digital", "onrender", "truth table"]


def test_example_has_no_public_identifiers():
    text = EXAMPLE_PATH.read_text(encoding="utf-8").lower()
    found = [w for w in PUBLIC_IDENTIFIERS if w in text]
    assert not found, f"cv.example.json contiene identificadores reales: {found}"


def _identifying(cv):
    """(ruta, texto) de los campos que identifican a la persona."""
    out = [("name", cv["name"]), ("summary.en", cv["summary"]["en"]), ("summary.es", cv["summary"]["es"])]
    out += [(f"contact.{k}", v) for k, v in cv["contact"].items()]
    for i, p in enumerate(cv["projects"]):
        out += [(f"projects[{i}].name", p["name"]), (f"projects[{i}].repo", p["repo"])]
        if p["demo"]:
            out.append((f"projects[{i}].demo", p["demo"]))
        out += [(f"projects[{i}].bullets.{l}[{j}]", b) for l in ("en", "es") for j, b in enumerate(p["bullets"][l])]
    for i, e in enumerate(cv["education"]):
        out += [(f"education[{i}].school", e["school"]), (f"education[{i}].dates", e["dates"])]
    for i, c in enumerate(cv["courses"]):
        out.append((f"courses[{i}].name", c["name"]))
    generic = {"native", "nativo"}
    for i, s in enumerate(cv["spokenLanguages"]):
        out += [(f"spokenLanguages[{i}].level.{l}", v) for l, v in s["level"].items() if v.lower() not in generic]
    return out


def test_example_does_not_contain_local_data():
    if not LOCAL_PATH.is_file():
        pytest.skip("cv/cv.local.json no existe (normal en CI)")
    local = json.loads(LOCAL_PATH.read_text(encoding="utf-8"))
    example_text = json.dumps(EXAMPLE, ensure_ascii=False).lower()
    example_values = {v.lower() for _, v in _identifying(EXAMPLE)}
    leaked = [path for path, value in _identifying(local)
              if value.strip() and (value.lower() in example_values
                                    or (len(value) >= 6 and value.lower() in example_text))]
    assert not leaked, f"cv.example.json repite datos de cv.local.json en: {leaked}"   # rutas, no valores


# ---------------------------------------------------------------------------
# build_data: off / auto
# ---------------------------------------------------------------------------
@pytest.fixture
def site_with_pdfs(tmp_path):
    """Copia de site/ con PDF "olvidados" en assets/cv/ (no deben publicarse nunca)."""
    site = tmp_path / "site"
    shutil.copytree(ROOT / "site", site)
    for name in render_cv.FILES.values():
        (site / "assets" / "cv" / name).write_bytes(b"%PDF-1.4 " + SECRET.encode())
    return site


def run_fixture_build(tmp_path, site, cfg_text):
    out = tmp_path / "_site"
    cfg = tmp_path / "cfg.json"
    cfg.write_text(cfg_text, encoding="utf-8")
    code = bd.main(["--fixture", str(FIXTURE), "--site", str(site), "--out", str(out), "--config", str(cfg)])
    return code, out


def test_off_publishes_nothing_of_the_cv(tmp_path, site_with_pdfs):
    code, out = run_fixture_build(tmp_path, site_with_pdfs, site_config("off"))
    assert code == 0
    html = (out / "index.html").read_text(encoding="utf-8")
    assert "Juan-Jose-Oviedo-CV" not in html and "assets/cv" not in html
    assert not (out / "assets" / "cv").exists()
    assert not list(out.rglob("*.pdf"))
    assert '"cv":{"enabled":false}' in html


def test_auto_never_copies_pdfs_from_site(tmp_path, site_with_pdfs):
    code, out = run_fixture_build(tmp_path, site_with_pdfs, site_config("auto"))
    assert code == 0
    assert not list(out.rglob("*.pdf"))                     # los genera render_cv.py
    assert "assets/cv/Juan-Jose-Oviedo-CV-EN.pdf" in (out / "index.html").read_text(encoding="utf-8")


def test_manual_mode_no_longer_exists():
    with pytest.raises(bd.BuildError, match="auto"):
        bd.load_config(site_config("manual"))


def _live(monkeypatch, tmp_path, mode, cv_data=None):
    recording = json.loads(FIXTURE.read_text(encoding="utf-8"))
    monkeypatch.setattr(bd, "UrllibTransport", lambda token, **kw: bd.FixtureTransport(recording))
    monkeypatch.setenv("GITHUB_TOKEN", "x")
    monkeypatch.setenv("WEB3FORMS_KEY", "public-key")
    monkeypatch.setenv("SITE_CONFIG", site_config(mode))
    output = tmp_path / "github_output"
    output.write_text("", encoding="utf-8")
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    if cv_data is not None:
        monkeypatch.setenv("CV_DATA", cv_data)
    out = tmp_path / "_site"
    code = bd.main(["--site", str(ROOT / "site"), "--out", str(out)])
    return code, out, output.read_text(encoding="utf-8")


def test_auto_in_ci_requires_cv_data(monkeypatch, tmp_path, capsys):
    code, out, outputs = _live(monkeypatch, tmp_path, "auto")
    assert code == 1 and not out.exists() and outputs == ""
    assert "CV_DATA" in capsys.readouterr().err


def test_auto_in_ci_rejects_invalid_cv_data_without_revealing(monkeypatch, tmp_path, capsys, cv):
    cv["contact"]["email"] = SECRET
    code, out, _ = _live(monkeypatch, tmp_path, "auto", json.dumps(cv))
    err = capsys.readouterr().err
    assert code == 1 and not out.exists()
    assert "contact.email" in err and SECRET not in err


def test_auto_in_ci_with_valid_cv_data(monkeypatch, tmp_path, cv):
    code, out, outputs = _live(monkeypatch, tmp_path, "auto", cv_schema.minify(cv))
    assert code == 0 and outputs == "cv_mode=auto\n"
    assert not (out / "assets" / "cv").exists()            # el paso "Generar el CV" lo crea


def test_off_in_ci_ignores_cv_data(monkeypatch, tmp_path):
    code, out, outputs = _live(monkeypatch, tmp_path, "off", "no es json")
    assert code == 0 and outputs == "cv_mode=off\n"
    assert "Juan-Jose-Oviedo-CV" not in (out / "index.html").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# render_cv.py (sin navegador: todo esto ocurre antes de abrir Chromium)
# ---------------------------------------------------------------------------
def test_render_requires_cv_data_env(tmp_path, capsys):
    out = tmp_path / "pdf"
    assert render_cv.main(["--data-env", "CV_DATA", "--out", str(out)]) == 1
    assert not out.exists()
    assert "CV_DATA" in capsys.readouterr().err


def test_render_rejects_invalid_data_without_revealing(tmp_path, monkeypatch, capsys, cv):
    cv["projects"][0]["bullets"]["en"] = [SECRET]
    monkeypatch.setenv("CV_DATA", json.dumps(cv))
    out = tmp_path / "pdf"
    assert render_cv.main(["--data-env", "CV_DATA", "--out", str(out)]) == 1
    captured = capsys.readouterr()
    assert not out.exists()
    assert "projects[0].bullets.en" in captured.err
    assert SECRET not in captured.err + captured.out


def test_render_rejects_broken_json_without_revealing(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CV_DATA", '{"name": "' + SECRET)
    assert render_cv.main(["--data-env", "CV_DATA", "--out", str(tmp_path / "pdf")]) == 1
    assert SECRET not in capsys.readouterr().err


def test_render_default_data_source(tmp_path, monkeypatch):
    monkeypatch.setattr(render_cv, "CV_DIR", tmp_path)
    (tmp_path / "cv.example.json").write_text("{}", encoding="utf-8")
    assert render_cv.load_data(None, None)[1] == "cv.example.json"
    (tmp_path / "cv.local.json").write_text("{}", encoding="utf-8")
    assert render_cv.load_data(None, None)[1] == "cv.local.json"


def test_render_prepares_temp_copy_outside_repo(tmp_path, cv):
    text = json.dumps(cv)
    render_cv.prepare(tmp_path, text)
    assert {p.name for p in (tmp_path / "cv").iterdir()} == {*render_cv.TEMPLATE, "cv.local.json"}
    assert (tmp_path / "cv" / "cv.local.json").read_text(encoding="utf-8") == text
    assert len(list((tmp_path / "site" / "assets" / "fonts").glob("*.woff2"))) == 5
    assert ROOT not in tmp_path.parents
