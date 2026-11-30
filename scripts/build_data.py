"""Construye _site/ a partir de site/ y de los datos del portafolio.

Flujo completo:
    SITE_CONFIG (validado) → API GraphQL de GitHub → transform() → _site/

Modos:
    (sin opciones)          API real con GITHUB_TOKEN; modo estricto (CI).
    --fixture ARCHIVO       grabación de la API, sin red (pruebas y desarrollo).
    --data ARCHIVO          datos ya transformados (desarrollo del front).
    --record ARCHIVO        graba las respuestas reales usando GH_RECORD_TOKEN.
    --probe                 diagnóstico de lo que el token puede leer.

    python scripts/build_data.py --fixture tests/fixtures/github_api.json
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
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cv_schema import CVError, parse_cv  # noqa: E402
from stack_names import stack_from_topics  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SITE = ROOT / "site"
DEFAULT_OUT = ROOT / "_site"

CV_MODES = ("off", "auto")
HIDEABLE_SECTIONS = ("activity", "contact")
# Configuración por defecto SOLO para desarrollo local (--data / --fixture).
DEV_CONFIG = {"hiddenRepos": [], "sections": {"activity": True, "contact": True}, "cv": {"mode": "auto"},
              "activityExclude": []}

# Lenguajes que GitHub cuenta pero que no describen el trabajo (maquetas,
# hojas de estilo): no entran en topLanguages ni en el stack por lenguajes.
EXCLUDED_LANGUAGES = frozenset({"HTML", "CSS", "SCSS"})
# Topics que no se muestran en el stack cuando se deriva de los topics.
EXCLUDED_STACK_TOPICS = frozenset({"html", "css", "pytest"})
PORTFOLIO_KEYS = {"name": str, "description_en": str, "stack": list}
MAX_PINNED = 6
MAX_COMMITS = 5
MAX_LANGUAGES = 3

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
         "cv": {"mode": "off" | "auto"},
         "activityExclude": ["repo", ...]}          # opcional, por defecto []

    hiddenRepos: el repo no aparece en ningún dato publicado.
    activityExclude: el repo solo se quita de recentCommits y topLanguages
    (sigue contando en publicRepos y puede estar fijado).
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

    if not isinstance(cfg, dict):
        raise BuildError("SITE_CONFIG debe ser un objeto.")
    cfg.setdefault("activityExclude", [])          # opcional
    expect_keys(cfg, ("hiddenRepos", "sections", "cv", "activityExclude"), "")
    for key in ("hiddenRepos", "activityExclude"):
        names = cfg[key]
        if not isinstance(names, list) or not all(isinstance(x, str) and x.strip() for x in names):
            raise BuildError(f"SITE_CONFIG.{key} debe ser una lista de nombres de repo.")
    expect_keys(cfg["sections"], HIDEABLE_SECTIONS, ".sections")
    for k, v in cfg["sections"].items():
        if not isinstance(v, bool):
            raise BuildError(f"SITE_CONFIG.sections.{k} debe ser true o false.")
    expect_keys(cfg["cv"], ("mode",), ".cv")
    if cfg["cv"]["mode"] not in CV_MODES:
        hint = ""
        if cfg["cv"]["mode"] == "manual":
            hint = ' ("manual" ya no existe: los PDF se generan en el workflow con "auto")'
        raise BuildError(f"SITE_CONFIG.cv.mode debe ser uno de {list(CV_MODES)}{hint}.")
    return cfg


# ---------------------------------------------------------------------------
# API GraphQL de GitHub
# ---------------------------------------------------------------------------
GRAPHQL_URL = "https://api.github.com/graphql"
DEFAULT_LOGIN = "juovvar"
RECORD_FORMAT = 1

PINNED_QUERY = """
query Pinned($login: String!) {
  user(login: $login) {
    id
    login
    pinnedItems(first: 6, types: REPOSITORY) {
      nodes {
        ... on Repository {
          name
          isPrivate
          description
          homepageUrl
          url
          pushedAt
          licenseInfo { spdxId }
          repositoryTopics(first: 20) { nodes { topic { name } } }
          languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } }
          portfolio: object(expression: "HEAD:.github/portfolio.json") { ... on Blob { text } }
          defaultBranchRef {
            target {
              ... on Commit {
                history(first: 10) {
                  nodes {
                    oid
                    checkSuites(first: 20) { nodes { status conclusion workflowRun { databaseId } } }
                  }
                }
              }
            }
          }
        }
      }
    }
  }
}
"""

REPOS_QUERY = """
query Repos($login: String!, $id: ID!, $after: String) {
  user(login: $login) {
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC, first: 100, after: $after,
                 orderBy: {field: NAME, direction: ASC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        name
        isFork
        isPrivate
        languages(first: 20, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } }
        defaultBranchRef {
          target {
            ... on Commit {
              history(first: 5, author: {id: $id}) { nodes { committedDate messageHeadline } }
            }
          }
        }
      }
    }
  }
}
"""


class UrllibTransport:
    """POST real a la API. El token solo vive en la cabecera; nunca se imprime."""

    def __init__(self, token: str, *, retries: int = 1, timeout: float = 30):
        if not token:
            raise BuildError("Falta el token de GitHub.")
        self._token = token
        self.retries = retries
        self.timeout = timeout

    def __repr__(self):  # por si acaba en un traceback
        return "UrllibTransport(<token oculto>)"

    def __call__(self, operation: str, query: str, variables: dict) -> dict:
        body = json.dumps({"query": query, "variables": variables, "operationName": operation}).encode()
        last = None
        for attempt in range(self.retries + 1):
            req = urllib.request.Request(GRAPHQL_URL, data=body, method="POST", headers={
                "Authorization": f"bearer {self._token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "portfolio-build",
            })
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                detail = ""
                try:
                    detail = json.loads(e.read().decode("utf-8")).get("message", "")
                except Exception:
                    pass
                last = f"HTTP {e.code}" + (f": {detail}" if detail else "")
                if e.code < 500:
                    break
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                reason = getattr(e, "reason", e)
                last = f"error de red ({type(reason).__name__})"
            except json.JSONDecodeError:
                last = "respuesta que no es JSON"
            if attempt < self.retries:
                time.sleep(2)
        raise BuildError(f"API de GitHub ({operation}): {last}")


class FixtureTransport:
    """Responde con una grabación de --record. Nunca usa la red."""

    def __init__(self, recording: dict):
        if not isinstance(recording, dict) or recording.get("format") != RECORD_FORMAT:
            raise BuildError("La grabación no tiene el formato esperado.")
        self.recording = recording
        self._map = {(x["operation"], _var_key(x["variables"])): x["response"] for x in recording["exchanges"]}

    def __call__(self, operation, query, variables):
        try:
            return self._map[(operation, _var_key(variables))]
        except KeyError:
            raise BuildError(f"La grabación no tiene respuesta para {operation} {variables}.") from None


class RecordingTransport:
    """Envuelve otro transporte y guarda (operación, variables, cuerpo)."""

    def __init__(self, inner):
        self.inner = inner
        self.exchanges = []

    def __call__(self, operation, query, variables):
        response = self.inner(operation, query, variables)
        self.exchanges.append({"operation": operation, "variables": dict(variables), "response": response})
        return response


def _var_key(variables: dict) -> str:
    return json.dumps(variables, sort_keys=True)


class GitHubClient:
    def __init__(self, transport, *, tolerant: bool = False):
        self.transport = transport
        self.tolerant = tolerant
        self.errors: list[dict] = []

    def query(self, operation: str, query: str, variables: dict) -> dict:
        body = self.transport(operation, query, variables)
        if not isinstance(body, dict):
            raise BuildError(f"API de GitHub ({operation}): respuesta inesperada.")
        if body.get("errors"):
            if not self.tolerant:
                kinds = sorted({str(e.get("type", "ERROR")) for e in body["errors"]})
                raise BuildError(f"API de GitHub ({operation}) devolvió errores: {kinds}")
            self.errors.extend(body["errors"])
        data = body.get("data")
        if not isinstance(data, dict) or not isinstance(data.get("user"), dict):
            raise BuildError(f"API de GitHub ({operation}): el usuario no es visible.")
        return data

    def fetch(self, login: str) -> dict:
        """Devuelve {"user": {...pinned}, "repositories": [nodos de todas las páginas]}."""
        user = self.query("Pinned", PINNED_QUERY, {"login": login})["user"]
        repos, after = [], None
        for _ in range(50):   # tope de seguridad: 5000 repos
            page = self.query("Repos", REPOS_QUERY, {"login": login, "id": user["id"], "after": after})
            conn = page["user"]["repositories"]
            repos.extend(n for n in conn["nodes"] if n)
            if not conn["pageInfo"]["hasNextPage"]:
                break
            after = conn["pageInfo"]["endCursor"]
        return {"user": user, "repositories": repos}


def resolve_login(cli_login: str | None) -> str:
    return cli_login or os.environ.get("GITHUB_REPOSITORY_OWNER") or DEFAULT_LOGIN


# ---------------------------------------------------------------------------
# Grabación (--record)
# ---------------------------------------------------------------------------
def _walk(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


def check_recording(recording: dict, token: str) -> None:
    """Comprobaciones antes de guardar una grabación. Lanza BuildError sin revelar el token."""
    if set(recording) != {"format", "recordedAt", "login", "exchanges"}:
        raise BuildError("grabación: claves de primer nivel inesperadas.")
    for x in recording["exchanges"]:
        if set(x) != {"operation", "variables", "response"}:
            raise BuildError("grabación: un intercambio tiene claves distintas de operation/variables/response.")
        if not isinstance(x["response"], dict) or not set(x["response"]) <= {"data", "errors"}:
            raise BuildError("grabación: una respuesta no es solo el cuerpo GraphQL.")
    text = json.dumps(recording, ensure_ascii=False)
    if token and token in text:
        raise BuildError("grabación: contiene el token. No se guarda.")
    if any(d.get("isPrivate") is True for d in _walk(recording)):
        raise BuildError("grabación: contiene un repo privado. No se guarda.")


def record(path: Path, login: str) -> dict:
    token = os.environ.get("GH_RECORD_TOKEN", "")
    if not token:
        raise BuildError("--record necesita la variable de entorno GH_RECORD_TOKEN.")
    rec = RecordingTransport(UrllibTransport(token))
    GitHubClient(rec).fetch(login)
    recording = {
        "format": RECORD_FORMAT,
        "recordedAt": now_iso(),
        "login": login,
        "exchanges": rec.exchanges,
    }
    check_recording(recording, token)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(recording, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return recording


# ---------------------------------------------------------------------------
# Diagnóstico (--probe): qué se puede leer con el token, sin datos sensibles
# ---------------------------------------------------------------------------
def _commits(repo: dict) -> list:
    target = (repo.get("defaultBranchRef") or {}).get("target") or {}
    return ((target.get("history") or {}).get("nodes")) or []


def probe_report(client: GitHubClient, login: str, hidden: set[str] | None) -> list[str]:
    """hidden=None significa "no sé cuáles están ocultos": no se imprime ningún nombre.

    La salida acaba en los logs de Actions, que en un repo público ve cualquiera.
    """
    lines = []
    try:
        raw = client.fetch(login)
    except BuildError as e:
        return [f"No se pudo consultar: {e}"]
    pinned = raw["user"].get("pinnedItems", {}).get("nodes") or []
    lines.append(f"pinnedItems: {'legible' if 'pinnedItems' in raw['user'] else 'NO legible'} · {len(pinned)} repos")
    for i, repo in enumerate(pinned, 1):
        name = repo.get("name") or "?"
        omit = repo.get("isPrivate") is not False or hidden is None or name.lower() in hidden
        label = f"pinned[{i}] (omitido)" if omit else f"pinned[{i}] {name}"
        if "portfolio" not in repo:
            pj = "error"
        elif repo["portfolio"] is None:
            pj = "ausente"
        else:
            pj = "legible" if isinstance(repo["portfolio"].get("text"), str) else "error"
        commits = _commits(repo)
        suites = [s for c in commits for s in ((c.get("checkSuites") or {}).get("nodes") or [])]
        runs = sum(1 for s in suites if s.get("workflowRun"))
        lines.append(f"  {label}: portfolio.json {pj} · history {len(commits)} commits · "
                     f"checkSuites {len(suites)} · workflowRun {'sí' if runs else 'no'} ({runs})")
    repos = raw["repositories"]
    with_hist = sum(1 for r in repos if _commits(r))
    lines.append(f"repositorios públicos: {len(repos)} · con history del autor: {with_hist}")
    if client.errors:
        lines.append("errores GraphQL:")
        for e in client.errors:
            path = ".".join(str(p) for p in (e.get("path") or []) if not isinstance(p, int))
            lines.append(f"  - {e.get('type', 'ERROR')} en {path or '(raíz)'}")
    else:
        lines.append("errores GraphQL: ninguno")
    return lines


def probe(login: str, config_raw: str | None) -> int:
    for var in ("GITHUB_TOKEN", "GH_RECORD_TOKEN"):
        if os.environ.get(var):
            break
    else:
        raise BuildError("--probe necesita GITHUB_TOKEN o GH_RECORD_TOKEN.")
    hidden = None
    try:
        hidden = {h.lower() for h in load_config(config_raw)["hiddenRepos"]}
    except BuildError:
        pass
    cfg_note = "válido" if hidden is not None else "ausente o inválido (no se muestran nombres de repos)"
    print(f"Token: {var} · usuario: {login} · SITE_CONFIG: {cfg_note}", flush=True)
    client = GitHubClient(UrllibTransport(os.environ[var]), tolerant=True)
    try:
        client.query("Pinned", "query Pinned($login: String!) { user(login: $login) { id } }", {"login": login})
    except BuildError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    client.errors.clear()
    for line in probe_report(client, login, hidden):
        print(line)
    return 0


# ---------------------------------------------------------------------------
# Transformación: respuestas de la API → datos del portafolio (función pura)
# ---------------------------------------------------------------------------
CI_FAILING = {"FAILURE", "TIMED_OUT", "STARTUP_FAILURE"}


def parse_portfolio_json(repo_name: str, blob) -> dict:
    """Lee .github/portfolio.json. Ausente → {}. Malformado → BuildError."""
    if blob is None:
        return {}
    text = blob.get("text") if isinstance(blob, dict) else None
    if not isinstance(text, str):
        raise BuildError(f"{repo_name}/.github/portfolio.json no se pudo leer como texto.")
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as e:
        raise BuildError(f"{repo_name}/.github/portfolio.json no es JSON válido: {e}") from None
    if not isinstance(obj, dict):
        raise BuildError(f"{repo_name}/.github/portfolio.json debe ser un objeto.")
    unknown = [k for k in obj if k not in PORTFOLIO_KEYS]
    if unknown:
        raise BuildError(f"{repo_name}/.github/portfolio.json: claves desconocidas {unknown}.")
    for key, typ in PORTFOLIO_KEYS.items():
        if key in obj and not isinstance(obj[key], typ):
            raise BuildError(f"{repo_name}/.github/portfolio.json: '{key}' tiene un tipo incorrecto.")
    if "stack" in obj and not all(isinstance(x, str) and x.strip() for x in obj["stack"]):
        raise BuildError(f"{repo_name}/.github/portfolio.json: 'stack' debe ser una lista de nombres.")
    return obj


def normalize_url(url) -> str | None:
    """homepageUrl → URL absoluta http(s), o None. Sin esquema se asume https://."""
    if not isinstance(url, str) or not url.strip():
        return None
    url = url.strip()
    if "://" not in url:
        if re.match(r"^[a-z][a-z0-9+.-]*:", url, re.I):   # mailto:, javascript:, …
            return None
        url = "https://" + url.lstrip("/")
    scheme, _, rest = url.partition("://")
    if scheme.lower() not in ("http", "https") or not rest or rest.startswith("/"):
        return None
    if re.search(r"[\s\"'<>]", url):
        return None
    return url


def ci_status(repo: dict) -> str:
    """Recorre los últimos commits y usa el primero con check suites de Actions terminadas."""
    for commit in _commits(repo):
        suites = [s for s in ((commit.get("checkSuites") or {}).get("nodes") or [])
                  if s and s.get("workflowRun") and s.get("status") == "COMPLETED"]
        if not suites:
            continue
        conclusions = {s.get("conclusion") for s in suites}
        if conclusions & CI_FAILING:
            return "failing"
        if conclusions == {"SUCCESS"}:
            return "passing"
        return "none"     # cancelados, omitidos, neutros…: no se afirma nada
    return "none"


def _languages(repo: dict) -> list[tuple[str, int]]:
    edges = (repo.get("languages") or {}).get("edges") or []
    return [(e["node"]["name"], int(e["size"])) for e in edges
            if e and e.get("node") and e["node"].get("name") not in EXCLUDED_LANGUAGES]


def transform_pinned(repo: dict) -> dict:
    meta = parse_portfolio_json(repo["name"], repo.get("portfolio"))
    es = (repo.get("description") or "").strip()
    en = (meta.get("description_en") or "").strip() or es
    if "stack" in meta:
        stack = [s.strip() for s in meta["stack"]]
    else:
        topics = [n["topic"]["name"] for n in ((repo.get("repositoryTopics") or {}).get("nodes") or [])
                  if n and n.get("topic")]
        stack = stack_from_topics(topics, EXCLUDED_STACK_TOPICS) or [name for name, _ in _languages(repo)]
    spdx = (repo.get("licenseInfo") or {}).get("spdxId")
    return {
        "name": (meta.get("name") or "").strip() or repo["name"],
        "repo": repo["name"],
        "description": {"en": en, "es": es},
        "stack": stack,
        "demo": normalize_url(repo.get("homepageUrl")),
        "url": repo["url"],
        "pushedAt": repo["pushedAt"],
        "ci": ci_status(repo),
        "license": None if spdx in (None, "", "NOASSERTION") else spdx,
    }


def transform(raw: dict, config: dict, generated_at: str) -> dict:
    """Pura: no hace red ni lee el entorno. Aplica hiddenRepos y activityExclude."""
    hidden = {h.lower() for h in config["hiddenRepos"]}
    no_activity = hidden | {a.lower() for a in config.get("activityExclude", [])}
    user = raw["user"]

    pinned = [transform_pinned(r) for r in (user.get("pinnedItems") or {}).get("nodes") or []
              if r and r.get("isPrivate") is False and r["name"].lower() not in hidden][:MAX_PINNED]

    public = [r for r in raw["repositories"] if r.get("isPrivate") is False and r["name"].lower() not in hidden]
    activity = [r for r in public if not r.get("isFork") and r["name"].lower() not in no_activity]

    totals: dict[str, int] = {}
    for r in activity:
        for name, size in _languages(r):
            totals[name] = totals.get(name, 0) + size
    grand = sum(totals.values())
    top = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))[:MAX_LANGUAGES]
    top_languages = [{"name": n, "percent": round(100 * s / grand)} for n, s in top] if grand else []

    commits = [{"date": c["committedDate"], "repo": r["name"], "message": c["messageHeadline"]}
               for r in activity for c in _commits(r)]
    commits.sort(key=lambda c: c["date"], reverse=True)

    return {
        "generatedAt": generated_at,
        "profile": {"login": user["login"], "publicRepos": len(public)},
        "topLanguages": top_languages,
        "pinned": pinned,
        "recentCommits": commits[:MAX_COMMITS],
    }


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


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


def check_cv_data(config: dict, strict: bool) -> None:
    """Con cv.mode "auto", el CI necesita CV_DATA válido (lo usa render_cv.py después).

    Se comprueba aquí, al principio, para fallar antes de construir nada. Los
    mensajes nombran rutas de campo, nunca valores.
    """
    if config["cv"]["mode"] != "auto":
        return
    raw = os.environ.get("CV_DATA")
    if not raw:
        if strict:
            raise BuildError("cv.mode=auto pero falta el secret CV_DATA.")
        print("AVISO: cv.mode=auto: genera los PDF con scripts/render_cv.py (no se copian de site/).",
              file=sys.stderr)
        return
    try:
        parse_cv(raw)
    except CVError as e:
        raise BuildError(f"CV_DATA no pasa la validación: {'; '.join(e.problems)}") from None


def write_step_outputs(config: dict) -> None:
    """En Actions, deja cv_mode en $GITHUB_OUTPUT para que el workflow decida los pasos del CV."""
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"cv_mode={config['cv']['mode']}\n")


def assemble(site_dir: Path, out_dir: Path, data: dict, config: dict, *, web3forms_key: str = "", strict: bool) -> None:
    """Copia site/ → out_dir/ de forma atómica e inyecta los datos."""
    contact_on = config["sections"]["contact"]

    if contact_on and not web3forms_key:
        msg = "WEB3FORMS_KEY no está definida: el formulario no podrá enviar."
        if strict:
            raise BuildError(msg)
        print(f"AVISO: {msg}", file=sys.stderr)

    data = finalize_data(data, config)
    out_dir = out_dir.resolve()
    tmp = Path(tempfile.mkdtemp(prefix="_site.tmp-", dir=out_dir.parent))
    try:
        # site/assets/cv/ nunca se copia: los PDF los genera render_cv.py directamente
        # en _site/assets/cv/ (cv.mode "auto"). Así un PDF local nunca se publica por error.
        def ignore(dirpath, names):
            skip = {n for n in names if n == ".gitkeep"}
            if Path(dirpath).resolve() == (site_dir / "assets").resolve():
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
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--fixture", type=Path, help="Grabación de la API (tests/fixtures/github_api.json); sin red.")
    mode.add_argument("--data", type=Path, help="JSON con los datos ya transformados (desarrollo del front).")
    mode.add_argument("--record", type=Path, metavar="ARCHIVO",
                      help="Graba las respuestas reales de la API (token en GH_RECORD_TOKEN) y termina.")
    mode.add_argument("--probe", action="store_true",
                      help="Diagnóstico: qué campos se pueden leer con el token, sin datos sensibles.")
    p.add_argument("--login", help="Usuario de GitHub (por defecto: GITHUB_REPOSITORY_OWNER o juovvar).")
    p.add_argument("--config", type=Path, help="Archivo con SITE_CONFIG (desarrollo); si no, la variable de entorno.")
    p.add_argument("--site", type=Path, default=DEFAULT_SITE, help="Carpeta fuente (por defecto: site/).")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Carpeta de salida (por defecto: _site/).")
    return p.parse_args(argv)


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):   # consola de Windows: mensajes en UTF-8
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args(argv)
    login = resolve_login(args.login)
    try:
        if args.probe:
            return probe(login, args.config.read_text(encoding="utf-8") if args.config
                         else os.environ.get("SITE_CONFIG"))
        if args.record:
            record(args.record, login)
            print(f"OK: grabación guardada en {args.record}")
            return 0

        if args.config:
            config = load_config(args.config.read_text(encoding="utf-8"))
        elif os.environ.get("SITE_CONFIG"):
            config = load_config(os.environ["SITE_CONFIG"])
        elif args.data or args.fixture:
            config = load_config(json.dumps(DEV_CONFIG))
        else:
            config = load_config(os.environ.get("SITE_CONFIG"))

        strict = not (args.data or args.fixture)
        check_cv_data(config, strict)
        if args.data:
            data = json.loads(args.data.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or "generatedAt" not in data:
                raise BuildError(f"{args.data}: no tiene la forma de los datos del portafolio.")
        elif args.fixture:
            try:
                recording = json.loads(args.fixture.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as e:
                raise BuildError(f"{args.fixture}: no se pudo leer la grabación ({e}).") from None
            transport = FixtureTransport(recording)
            raw = GitHubClient(transport).fetch(recording.get("login") or login)
            data = transform(raw, config, recording["recordedAt"])   # reproducible
        else:
            raw = GitHubClient(UrllibTransport(os.environ.get("GITHUB_TOKEN", ""))).fetch(login)
            data = transform(raw, config, now_iso())

        assemble(args.site, args.out, data, config,
                 web3forms_key=os.environ.get("WEB3FORMS_KEY", ""), strict=strict)
        write_step_outputs(config)
    except BuildError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(f"OK: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
