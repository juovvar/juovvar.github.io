"""Guardia permanente sobre site/ (fase 5). Sin red ni navegador.

Comprueba las reglas de CLAUDE.md que se pueden verificar leyendo los archivos:
CSP exacta, nada en línea, cero terceros, nombres de clase/ID sin palabras que
activan filtros cosméticos, traducciones completas y coherentes.
La auditoría en navegador (DOM final, peticiones, contraste, foco) está en
scripts/dev/audit.py.
"""
from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
HTML_FILES = sorted(SITE.rglob("*.html"))
JS_FILES = sorted((SITE / "assets" / "js").glob("*.js"))
CSS_FILES = sorted((SITE / "assets" / "css").glob("*.css"))
I18N = {lang: json.loads((SITE / "i18n" / f"{lang}.json").read_text(encoding="utf-8")) for lang in ("en", "es")}

# CLAUDE.md · "Seguridad y compatibilidad con bloqueadores"
FORBIDDEN_WORDS = frozenset({
    "ad", "ads", "advert", "banner", "sponsor", "promo", "social", "share", "popup", "modal",
    "cookie", "newsletter", "subscribe", "linkedin", "twitter", "facebook", "track",
})

CSP_INDEX = ("default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; "
             "img-src 'self' data:; connect-src 'self' https://api.web3forms.com; "
             "form-action 'self' https://api.web3forms.com; base-uri 'self'; object-src 'none'; frame-src 'none'")
CSP_404 = ("default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; "
           "img-src 'self' data:; connect-src 'self'; form-action 'self'; base-uri 'self'; "
           "object-src 'none'; frame-src 'none'")

# Únicos destinos externos permitidos: enlaces normales (navegación del usuario)
# y el envío del formulario. Ninguno se carga como recurso.
ALLOWED_LINK_HOSTS = {"github.com", "www.linkedin.com", "api.web3forms.com"}
SITE_HOST = "juovvar.github.io"
XML_NAMESPACES = {"http://www.w3.org/2000/svg"}


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


def bad_segments(name: str) -> list[str]:
    """Segmentos prohibidos de un nombre de clase/ID (se parte por - y _)."""
    return [seg for seg in re.split(r"[-_]+", name.lower()) if seg in FORBIDDEN_WORDS]


class _Collector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict]] = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, {k: (v or "") for k, v in attrs}))

    handle_startendtag = handle_starttag


def parse(p: Path) -> list[tuple[str, dict]]:
    c = _Collector()
    c.feed(read(p))
    return c.tags


# ---------------------------------------------------------------------------
# La regla de nombres
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("name, bad", [
    ("section__head", []), ("contact__lead", []), ("is-fading", []), ("loading", []),
    ("ad-slot", ["ad"]), ("share_box", ["share"]), ("card--Sponsor", ["sponsor"]), ("x__modal", ["modal"]),
])
def test_bad_segments_rule(name, bad):
    assert bad_segments(name) == bad


# ---------------------------------------------------------------------------
# CSP y nada en línea
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("page, expected", [("index.html", CSP_INDEX), ("404.html", CSP_404)])
def test_csp_is_exactly_the_final_one(page, expected):
    metas = [a for t, a in parse(SITE / page)
             if t == "meta" and a.get("http-equiv", "").lower() == "content-security-policy"]
    assert len(metas) == 1
    assert metas[0]["content"] == expected
    assert "unsafe-inline" not in expected and "unsafe-eval" not in expected


@pytest.mark.parametrize("path", HTML_FILES, ids=rel)
def test_html_has_no_inline_styles_scripts_or_handlers(path):
    for tag, attrs in parse(path):
        assert "style" not in attrs, f"{rel(path)}: atributo style en <{tag}>"
        assert not [a for a in attrs if a.startswith("on")], f"{rel(path)}: manejador en línea en <{tag}>"
        assert tag != "style", f"{rel(path)}: <style> en línea"
        assert tag not in ("iframe", "embed", "object", "frame"), f"{rel(path)}: <{tag}>"
        if tag == "script":
            if attrs.get("type") == "application/json":
                assert attrs.get("id") == "portfolio-data"
            else:
                assert attrs.get("type") == "module" and attrs.get("src", "").startswith("assets/js/"), \
                    f"{rel(path)}: <script> que no es un módulo propio"
    text = read(path)
    for m in re.finditer(r"<script\b[^>]*>(.*?)</script>", text, re.S | re.I):
        if 'type="application/json"' not in m.group(0):
            assert not m.group(1).strip(), f"{rel(path)}: <script> con código en línea"
    assert "javascript:" not in text.lower()


@pytest.mark.parametrize("path", JS_FILES, ids=rel)
def test_js_generates_no_inline_styles_or_handlers(path):
    text = read(path)
    assert not re.search(r"\sstyle=", text), f"{rel(path)}: genera style=\"\""
    assert not re.search(r"\son[a-z]+=", text), f"{rel(path)}: genera manejadores en línea"
    assert not re.search(r"\beval\(|new Function\(|setTimeout\(\s*[\"'`]", text)
    assert "<style" not in text and "<iframe" not in text


# ---------------------------------------------------------------------------
# Cero terceros
# ---------------------------------------------------------------------------
def _urls(text: str) -> list[str]:
    return re.findall(r"""https?://[^\s"'`<>);\\]+""", text)


@pytest.mark.parametrize("path", [*HTML_FILES, *JS_FILES, *CSS_FILES, *sorted((SITE / "i18n").glob("*.json")),
                                  SITE / "favicon.svg", SITE / "robots.txt"], ids=rel)
def test_only_allowed_external_urls(path):
    for url in _urls(read(path)):
        if url in XML_NAMESPACES:
            continue
        host = re.match(r"https?://([^/?#:]+)", url).group(1).lower()
        assert url.startswith("https://"), f"{rel(path)}: URL sin https: {url}"
        if host == SITE_HOST:
            continue  # URL del propio sitio
        assert host in ALLOWED_LINK_HOSTS, f"{rel(path)}: destino externo no permitido: {url}"

@pytest.mark.parametrize("path", HTML_FILES, ids=rel)
def test_no_external_resources_loaded(path):
    """Lo que el navegador carga solo (src, link href, poster…) es del mismo origen."""
    for tag, attrs in parse(path):
        refs = [attrs.get("src"), attrs.get("poster"), attrs.get("srcset")]
        if tag == "link":
            refs.append(attrs.get("href"))
        for ref in filter(None, refs):
            assert not re.match(r"^(https?:)?//", ref), f"{rel(path)}: recurso externo en <{tag}>: {ref}"


def test_external_web3forms_only_as_form_target():
    for path in [*HTML_FILES, *JS_FILES]:
        for url in _urls(read(path)):
            if "api.web3forms.com" in url:      # el origen (en la CSP) o el endpoint del formulario
                assert url in ("https://api.web3forms.com", "https://api.web3forms.com/submit"), f"{rel(path)}: {url}"


@pytest.mark.parametrize("path", CSS_FILES, ids=rel)
def test_css_loads_nothing_external(path):
    text = read(path)
    assert "@import" not in text
    for ref in re.findall(r"url\(\s*['\"]?([^'\")]+)", text):
        assert not re.match(r"^([a-z]+:)?//", ref, re.I), f"{rel(path)}: url({ref}) externa"
        if not ref.startswith("data:"):
            assert (path.parent / ref).resolve().is_file(), f"{rel(path)}: url({ref}) no existe"


def test_fonts_are_self_hosted_with_license():
    assert (SITE / "assets" / "fonts" / "OFL.txt").is_file()
    refs = [ref for p in CSS_FILES for ref in re.findall(r"url\(\s*['\"]?([^'\")]+\.woff2?)", read(p))]
    assert len(refs) >= 4
    assert all(ref.endswith(".woff2") and "fonts/" in ref for ref in refs)


# ---------------------------------------------------------------------------
# Nombres de clases e IDs
# ---------------------------------------------------------------------------
def _html_names(path):
    for _, attrs in parse(path):
        yield from attrs.get("class", "").split()
        if attrs.get("id"):
            yield attrs["id"]


def _js_names(text):
    for m in re.finditer(r"""\b(?:class|id)="([^"]*)\"""", text):
        yield from re.sub(r"\$\{[^}]*\}", " ", m.group(1)).split()
    for m in re.finditer(r"""classList\.(?:add|remove|toggle|contains)\(([^)]*)\)""", text):
        yield from re.findall(r"""["'`]([\w-]+)["'`]""", m.group(1))
    # Valores que se interpolan en class="… ${x}": literales con forma BEM
    yield from re.findall(r"""["'`]([a-z][a-z0-9]*(?:--|__)[a-z0-9_-]+)["'`]""", text)
    # Prefijos de IDs generados: id="card-${i}" → "card"
    yield from re.findall(r"""`([a-z][\w-]*?)-\$\{""", text)


def _css_names(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    for block in re.findall(r"([^{}]+)\{", text):
        if block.strip().startswith("@"):
            continue
        yield from re.findall(r"[.#](-?[_a-zA-Z][\w-]*)", re.sub(r"\([^)]*\)", "", block))


def _all_names():
    for p in HTML_FILES:
        for n in _html_names(p):
            yield rel(p), n
    for p in JS_FILES:
        for n in _js_names(read(p)):
            yield rel(p), n
    for p in CSS_FILES:
        for n in _css_names(read(p)):
            yield rel(p), n


def test_class_and_id_names_have_no_forbidden_words():
    names = list(_all_names())
    assert len({n for _, n in names}) > 80          # el extractor funciona
    bad = sorted({(f, n, tuple(bad_segments(n))) for f, n in names if bad_segments(n)})
    assert not bad, f"nombres prohibidos: {bad}"


def test_extractor_sees_js_generated_names():
    found = {n for p in JS_FILES for n in _js_names(read(p))}
    assert {"card__name", "ci--passing", "ci--failing", "is-fading", "card", "status-title"} <= found


# ---------------------------------------------------------------------------
# Traducciones
# ---------------------------------------------------------------------------
def test_en_and_es_have_exactly_the_same_keys():
    assert set(I18N["en"]) == set(I18N["es"]), {
        "solo en en": sorted(set(I18N["en"]) - set(I18N["es"])),
        "solo en es": sorted(set(I18N["es"]) - set(I18N["en"])),
    }


def test_translations_are_non_empty_and_keep_placeholders():
    for key in I18N["en"]:
        en, es = I18N["en"][key], I18N["es"][key]
        assert isinstance(en, str) and en.strip() and isinstance(es, str) and es.strip(), key
        assert set(re.findall(r"\{\w+\}", en)) == set(re.findall(r"\{\w+\}", es)), key


def _used_keys():
    keys = set()
    for p in HTML_FILES:
        for _, attrs in parse(p):
            if "data-i18n" in attrs:
                keys.add(attrs["data-i18n"])
            for pair in filter(None, attrs.get("data-i18n-attr", "").split(",")):
                keys.add(pair.split(":")[1].strip())
    for p in JS_FILES:
        code = re.sub(r"/\*.*?\*/|(?<!:)//[^\n]*", "", read(p), flags=re.S)   # sin comentarios
        keys |= set(re.findall(r"""\bt\(\s*["']([\w]+)["']""", code))
    return keys


def test_every_used_key_exists():
    used = _used_keys()
    assert len(used) > 20
    missing = sorted(k for k in used if k not in I18N["en"] and f"{k}_other" not in I18N["en"])
    assert not missing, f"claves sin traducción: {missing}"


def test_plural_keys_have_one_and_other():
    for lang, d in I18N.items():
        for key in d:
            if key.endswith("_one"):
                assert key[:-4] + "_other" in d, f"{lang}: {key} sin _other"


# ---------------------------------------------------------------------------
# HTML semántico y accesibilidad estática
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("path", HTML_FILES, ids=rel)
def test_semantic_basics(path):
    tags = parse(path)
    names = [t for t, _ in tags]
    assert names.count("h1") == 1
    assert names.count("main") == 1
    html = next(a for t, a in tags if t == "html")
    assert html.get("lang") == "en"
    ids = [a["id"] for _, a in tags if a.get("id")]
    assert len(ids) == len(set(ids)), "IDs repetidos"
    for t, a in tags:
        if t == "svg":
            assert a.get("aria-hidden") == "true", f"{rel(path)}: svg decorativo sin aria-hidden"
        if t == "img":
            assert "alt" in a


def test_form_controls_have_labels():
    tags = parse(SITE / "index.html")
    label_for = {a["for"] for t, a in tags if t == "label" and "for" in a}
    for t, a in tags:
        if t in ("input", "textarea", "select") and a.get("type") != "hidden":
            assert a.get("id") in label_for, f"control sin <label>: {a.get('id')}"


def _css_rules(css):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    for sel, body in re.findall(r"([^{}@]+)\{([^{}]*)\}", css):
        yield [s.strip() for s in sel.split(",")], body


def test_css_respects_reduced_motion_and_focus():
    css = "".join(read(p) for p in CSS_FILES)
    assert "@media (prefers-reduced-motion: reduce)" in css
    rules = list(_css_rules(css))
    visible = {s for sels, body in rules if "--focus-ring" in body for s in sels if s.endswith(":focus-visible")}
    assert ":focus-visible" in visible                      # anillo global
    for sels, body in rules:
        if re.search(r"outline:\s*(none|0)\s*;?", body):
            for s in sels:
                base = re.sub(r":focus$", "", s)
                assert f"{base}:focus-visible" in visible, f"'{s}' quita el outline sin :focus-visible propio"


# ---------------------------------------------------------------------------
# cv/ (plantilla del CV: no se publica, pero sigue las mismas reglas)
# ---------------------------------------------------------------------------
CV_DIR = ROOT / "cv"
CV_HTML = CV_DIR / "cv.html"
CV_JS = sorted(CV_DIR.glob("*.js"))
CV_CSS = sorted(CV_DIR.glob("*.css"))
LOCAL_HELP_URL = "http://localhost:8000/cv/cv.html"     # texto de ayuda, no es un recurso
CSP_CV = ("default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
          "connect-src 'self'; form-action 'none'; base-uri 'self'; object-src 'none'; frame-src 'none'")


def test_cv_files_exist():
    assert CV_HTML.is_file() and CV_JS and CV_CSS
    assert {p.name for p in CV_CSS} == {"cv.css", "cv-a4.css"}


def test_cv_csp_is_exact():
    metas = [a for t, a in parse(CV_HTML)
             if t == "meta" and a.get("http-equiv", "").lower() == "content-security-policy"]
    assert len(metas) == 1 and metas[0]["content"] == CSP_CV


def test_cv_html_has_no_inline_styles_scripts_or_external_resources():
    for tag, attrs in parse(CV_HTML):
        assert "style" not in attrs, f"cv.html: atributo style en <{tag}>"
        assert not [a for a in attrs if a.startswith("on")], f"cv.html: manejador en línea en <{tag}>"
        assert tag not in ("style", "iframe", "embed", "object", "frame"), f"cv.html: <{tag}>"
        if tag == "script":
            assert attrs.get("type") == "module" and attrs.get("src") == "cv.js"
        for ref in filter(None, [attrs.get("src"), attrs.get("href") if tag == "link" else None]):
            assert not re.match(r"^([a-z]+:)?//", ref, re.I), f"cv.html: recurso externo {ref}"
    text = read(CV_HTML)
    for m in re.finditer(r"<script\b[^>]*>(.*?)</script>", text, re.S | re.I):
        assert not m.group(1).strip(), "cv.html: <script> con código en línea"
    assert not [u for u in _urls(text) if u not in XML_NAMESPACES | {LOCAL_HELP_URL}], "cv.html: URL externa"


@pytest.mark.parametrize("path", CV_JS, ids=rel)
def test_cv_js_no_inline_styles_handlers_or_external_requests(path):
    text = read(path)
    assert not re.search(r"\sstyle=", text) and ".style." not in text, f"{rel(path)}: estilos en línea"
    assert not re.search(r"\son[a-z]+=", text), f"{rel(path)}: manejadores en línea"
    assert not re.search(r"\beval\(|new Function\(", text)
    assert "<style" not in text and "<iframe" not in text and "<script" not in text
    assert not [u for u in _urls(text) if u != LOCAL_HELP_URL], f"{rel(path)}: URL externa en el código"
    # Solo pide archivos propios: los datos (local o ejemplo) y cv-a4.css
    requested = sorted(re.findall(r"""(?:new URL|\bget)\(["']([^"']+\.(?:json|css|js))["']""", text))
    assert requested == ["cv-a4.css", "cv.example.json", "cv.local.json"]


@pytest.mark.parametrize("path", CV_CSS, ids=rel)
def test_cv_css_loads_nothing_external(path):
    text = read(path)
    assert "@import" not in text
    for ref in re.findall(r"url\(\s*['\"]?([^'\")]+)", text):
        assert not re.match(r"^([a-z]+:)?//", ref, re.I), f"{rel(path)}: url({ref}) externa"
        if not ref.startswith("data:"):
            assert (path.parent / ref).resolve().is_file(), f"{rel(path)}: url({ref}) no existe"
            assert ref.startswith("../site/assets/fonts/") and ref.endswith(".woff2")


def test_cv_names_have_no_forbidden_words():
    names = [*_html_names(CV_HTML)]
    for p in CV_JS:
        names += list(_js_names(read(p)))
    for p in CV_CSS:
        names += list(_css_names(read(p)))
    assert {"cv-project__name", "cv-entry__date", "sheet", "toolbar", "page-probe"} <= set(names)
    bad = sorted({n for n in names if bad_segments(n)})
    assert not bad, f"cv/: nombres prohibidos {bad}"


def _cv_i18n_keys(lang):
    text = read(CV_DIR / "cv.js")
    block = re.search(rf"\n  {lang}: \{{(.*?)\n  \}}", text, re.S).group(1)
    return set(re.findall(r"\b(\w+):", re.sub(r"`[^`]*`|\"[^\"]*\"", "", block)))


def test_cv_ui_texts_have_same_keys_in_en_and_es():
    en, es = _cv_i18n_keys("en"), _cv_i18n_keys("es")
    assert len(en) > 15 and en == es
