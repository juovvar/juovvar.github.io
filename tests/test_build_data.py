"""Pruebas de scripts/build_data.py. Nunca usan red.

Todo parte de tests/fixtures/github_api.json, grabado de la API real con
`build_data.py --record`. Cada caso modifica una copia profunda.
"""
from __future__ import annotations

import copy
import io
import json
import re
import sys
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_data as bd  # noqa: E402
from stack_names import stack_from_topics, stack_name  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "github_api.json"
SITE = ROOT / "site"
FAKE_TOKEN = "ghp_FAKEtoken0123456789abcdefFAKE"
_RECORDING = json.loads(FIXTURE.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Ayudas
# ---------------------------------------------------------------------------
@pytest.fixture
def rec():
    return copy.deepcopy(_RECORDING)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for var in ("SITE_CONFIG", "WEB3FORMS_KEY", "GITHUB_TOKEN", "GH_RECORD_TOKEN", "GITHUB_REPOSITORY_OWNER"):
        monkeypatch.delenv(var, raising=False)

    def no_network(*a, **kw):     # las pruebas nunca usan red; un caso puede sustituirlo
        raise AssertionError("prueba intentó usar la red")
    monkeypatch.setattr(bd.urllib.request, "urlopen", no_network)


def exchange(rec, operation):
    return next(x for x in rec["exchanges"] if x["operation"] == operation)


def pinned_nodes(rec):
    return exchange(rec, "Pinned")["response"]["data"]["user"]["pinnedItems"]["nodes"]


def pinned(rec, name):
    return next(r for r in pinned_nodes(rec) if r["name"] == name)


def repo_nodes(rec):
    return [n for x in rec["exchanges"] if x["operation"] == "Repos"
            for n in x["response"]["data"]["user"]["repositories"]["nodes"]]


def repo(rec, name):
    return next(r for r in repo_nodes(rec) if r["name"] == name)


def config(**over):
    cfg = {"hiddenRepos": [], "sections": {"activity": True, "contact": True}, "cv": {"mode": "manual"}}
    cfg.update(over)
    return bd.load_config(json.dumps(cfg))


def transform(rec, cfg=None):
    raw = bd.GitHubClient(bd.FixtureTransport(rec)).fetch(rec["login"])
    return bd.transform(raw, cfg or config(), rec["recordedAt"])


def project(data, repo_name):
    return next(p for p in data["pinned"] if p["repo"] == repo_name)


def set_suites(repo_node, per_commit):
    """per_commit: lista (del más reciente al más antiguo) de listas de suites."""
    nodes = repo_node["defaultBranchRef"]["target"]["history"]["nodes"]
    for commit, suites in zip(nodes, per_commit):
        commit["checkSuites"]["nodes"] = suites


def suite(status="COMPLETED", conclusion="SUCCESS", run=True):
    return {"status": status, "conclusion": conclusion, "workflowRun": {"databaseId": 1} if run else None}


def write_json(path: Path, obj) -> Path:
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return path


def build(tmp_path, rec, cfg=None, extra=()):
    """Ejecuta main() con --fixture; devuelve (código, carpeta de salida)."""
    out = tmp_path / "_site"
    fixture = write_json(tmp_path / "rec.json", rec)
    args = ["--fixture", str(fixture), "--site", str(SITE), "--out", str(out), *extra]
    if cfg is not None:
        args += ["--config", str(write_json(tmp_path / "cfg.json", cfg))]
    return bd.main(args), out


def published_data(out: Path) -> dict:
    html = (out / "index.html").read_text(encoding="utf-8")
    m = re.search(r'<script type="application/json" id="portfolio-data">(.*?)</script>', html, re.S)
    return json.loads(m.group(1))


class FakeTransport:
    """Sustituye a UrllibTransport: responde con la grabación y recuerda el token."""

    def __init__(self, recording, token=None):
        self.inner = bd.FixtureTransport(recording)
        self.token = token

    def __call__(self, operation, query, variables):
        return self.inner(operation, query, variables)


def patch_urllib_transport(monkeypatch, recording):
    monkeypatch.setattr(bd, "UrllibTransport", lambda token, **kw: FakeTransport(recording, token))


# ---------------------------------------------------------------------------
# La grabación
# ---------------------------------------------------------------------------
def test_recording_passes_its_own_checks(rec):
    bd.check_recording(rec, FAKE_TOKEN)
    assert not any(d.get("isPrivate") is True for d in bd._walk(rec))
    assert len(pinned_nodes(rec)) == 3
    assert all(r["portfolio"] is not None for r in pinned_nodes(rec))


def test_check_recording_rejects_token_without_revealing_it(rec):
    pinned(rec, "simulador")["description"] = f"leak {FAKE_TOKEN}"
    with pytest.raises(bd.BuildError) as e:
        bd.check_recording(rec, FAKE_TOKEN)
    assert FAKE_TOKEN not in str(e.value)


def test_check_recording_rejects_private_repo(rec):
    repo_nodes(rec)[0]["isPrivate"] = True
    with pytest.raises(bd.BuildError, match="privado"):
        bd.check_recording(rec, FAKE_TOKEN)


def test_check_recording_rejects_anything_but_bodies(rec):
    exchange(rec, "Pinned")["headers"] = {"x": "y"}
    with pytest.raises(bd.BuildError):
        bd.check_recording(rec, FAKE_TOKEN)
    del exchange(rec, "Pinned")["headers"]
    exchange(rec, "Pinned")["response"]["extensions"] = {}
    with pytest.raises(bd.BuildError):
        bd.check_recording(rec, FAKE_TOKEN)


def test_record_writes_checked_file(tmp_path, monkeypatch, rec):
    monkeypatch.setenv("GH_RECORD_TOKEN", FAKE_TOKEN)
    patch_urllib_transport(monkeypatch, rec)
    out = tmp_path / "rec.json"
    assert bd.main(["--record", str(out)]) == 0
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["format"] == 1 and saved["login"] == "juovvar"
    assert [x["response"] for x in saved["exchanges"]] == [x["response"] for x in rec["exchanges"]]
    assert FAKE_TOKEN not in out.read_text(encoding="utf-8")


def test_record_refuses_to_write_when_check_fails(tmp_path, monkeypatch, rec, capsys):
    monkeypatch.setenv("GH_RECORD_TOKEN", FAKE_TOKEN)
    pinned(rec, "simulador")["description"] = FAKE_TOKEN
    patch_urllib_transport(monkeypatch, rec)
    out = tmp_path / "rec.json"
    assert bd.main(["--record", str(out)]) == 1
    assert not out.exists()
    assert FAKE_TOKEN not in capsys.readouterr().err


def test_record_requires_its_own_token(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", FAKE_TOKEN)        # no vale para grabar
    assert bd.main(["--record", str(tmp_path / "x.json")]) == 1


# ---------------------------------------------------------------------------
# Transformación con los datos reales
# ---------------------------------------------------------------------------
def test_transform_real_recording(rec):
    data = transform(rec)
    assert data["generatedAt"] == rec["recordedAt"]
    assert [p["repo"] for p in data["pinned"]] == ["trazabilidad-cafe-cauca", "simulador", "biblioteca-digital"]
    p = project(data, "trazabilidad-cafe-cauca")
    assert p["name"] == "Bitácora Cafetera"
    assert p["description"]["en"].startswith("Traceability system")
    assert p["description"]["es"] == pinned(rec, "trazabilidad-cafe-cauca")["description"]
    assert p["license"] == "MIT" and p["ci"] == "none"
    assert data["profile"] == {"login": "juovvar", "publicRepos": 6}


def test_hidden_repo_absent_from_every_published_field(tmp_path, rec):
    code, out = build(tmp_path, rec, {"hiddenRepos": ["Simulador"],     # sin distinguir mayúsculas
                                      "sections": {"activity": True, "contact": True}, "cv": {"mode": "manual"}})
    assert code == 0
    data = published_data(out)
    assert "simulador" not in json.dumps(data).lower()
    assert "simulador" not in (out / "index.html").read_text(encoding="utf-8").lower()
    assert data["profile"]["publicRepos"] == 5
    assert all(c["repo"] != "simulador" for c in data["recentCommits"])


def test_hidden_repo_languages_do_not_count(rec):
    for r in repo_nodes(rec):
        r["languages"]["edges"] = []
    repo(rec, "simulador")["languages"]["edges"] = [{"size": 100, "node": {"name": "Java"}}]
    repo(rec, "biblioteca-digital")["languages"]["edges"] = [{"size": 100, "node": {"name": "PHP"}}]
    data = transform(rec, config(hiddenRepos=["simulador"]))
    assert data["topLanguages"] == [{"name": "PHP", "percent": 100}]


def test_private_pinned_repo_is_excluded(rec):
    pinned(rec, "simulador")["isPrivate"] = True
    repo(rec, "biblioteca-digital")["isPrivate"] = True
    data = transform(rec)
    assert [p["repo"] for p in data["pinned"]] == ["trazabilidad-cafe-cauca", "biblioteca-digital"]
    assert data["profile"]["publicRepos"] == 5


def test_at_most_six_pinned(rec):
    nodes = pinned_nodes(rec)
    nodes.extend(copy.deepcopy(nodes[0]) for _ in range(5))
    assert len(transform(rec)["pinned"]) == 6


def test_without_portfolio_json_uses_repo_name_and_es_description(rec):
    node = pinned(rec, "simulador")
    node["portfolio"] = None
    p = project(transform(rec), "simulador")
    assert p["name"] == "simulador"
    assert p["description"]["en"] == p["description"]["es"] == node["description"]
    # Sin "stack": topics mapeados, sin html/css/pytest
    assert p["stack"] == ["HTTP server", "Java 21", "JavaScript"]


@pytest.mark.parametrize("text", [
    "{bad json",
    "[]",
    '{"name": "X", "unexpected": 1}',
    '{"stack": "Python"}',
    '{"stack": ["Python", ""]}',
    '{"name": 3}',
])
def test_malformed_portfolio_json_fails(rec, text):
    pinned(rec, "simulador")["portfolio"] = {"text": text}
    with pytest.raises(bd.BuildError, match="simulador/.github/portfolio.json"):
        transform(rec)


def test_malformed_portfolio_json_stops_build(tmp_path, rec):
    pinned(rec, "simulador")["portfolio"] = {"text": "{bad"}
    code, out = build(tmp_path, rec)
    assert code == 1 and not out.exists()


def test_missing_description_gives_empty_strings(rec):
    node = pinned(rec, "biblioteca-digital")
    node["description"] = None
    node["portfolio"] = None
    assert project(transform(rec), "biblioteca-digital")["description"] == {"en": "", "es": ""}


# ---------------------------------------------------------------------------
# stack
# ---------------------------------------------------------------------------
def test_stack_from_portfolio_json_keeps_author_order(rec):
    data = transform(rec)
    assert project(data, "trazabilidad-cafe-cauca")["stack"] == ["Python", "Flask", "MongoDB Atlas", "JavaScript", "pytest"]
    assert project(data, "simulador")["stack"] == ["Java 21", "Docker", "JavaScript"]


def test_stack_from_topics_when_portfolio_has_no_stack(rec):
    node = pinned(rec, "biblioteca-digital")
    meta = json.loads(node["portfolio"]["text"])
    del meta["stack"]
    node["portfolio"]["text"] = json.dumps(meta)
    assert project(transform(rec), "biblioteca-digital")["stack"] == ["JavaScript", "MySQL", "PHP"]


def test_stack_from_languages_without_topics_or_stack(rec):
    node = pinned(rec, "simulador")
    node["portfolio"] = None
    node["repositoryTopics"]["nodes"] = []
    assert project(transform(rec), "simulador")["stack"] == ["Java", "JavaScript", "Dockerfile"]


def test_stack_names():
    assert stack_name("mongodb-atlas") == "MongoDB Atlas"
    assert stack_name("java-21") == "Java 21"
    assert stack_name("some-new-thing") == "Some new thing"
    assert stack_from_topics(["javascript", "javascript-vanilla", "html", "pytest", "flask"],
                             bd.EXCLUDED_STACK_TOPICS) == ["JavaScript", "Flask"]


# ---------------------------------------------------------------------------
# demo (normalize_url)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("raw, expected", [
    ("https://bitacora-cafetera.onrender.com/", "https://bitacora-cafetera.onrender.com/"),
    ("http://example.com", "http://example.com"),
    ("biblioteca-digital.infinityfreeapp.com/", "https://biblioteca-digital.infinityfreeapp.com/"),
    ("  example.com/path  ", "https://example.com/path"),
    ("//example.com", "https://example.com"),
    ("javascript:alert(1)", None),
    ("mailto:a@b.c", None),
    ("ftp://example.com", None),
    ("https://", None),
    ('https://example.com/"><script>', None),
    ("", None),
    (None, None),
])
def test_normalize_url(raw, expected):
    assert bd.normalize_url(raw) == expected


def test_demo_without_scheme_in_real_recording(rec):
    assert project(transform(rec), "biblioteca-digital")["demo"] == "https://biblioteca-digital.infinityfreeapp.com/"


def test_no_homepage_gives_null_demo(rec):
    pinned(rec, "simulador")["homepageUrl"] = None
    assert project(transform(rec), "simulador")["demo"] is None


# ---------------------------------------------------------------------------
# Licencia y CI
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("info", [None, {"spdxId": "NOASSERTION"}, {"spdxId": None}])
def test_missing_license_is_null(rec, info):
    pinned(rec, "simulador")["licenseInfo"] = info
    assert project(transform(rec), "simulador")["license"] is None


def test_ci_none_in_real_recording_queued_without_runs(rec):
    assert {p["ci"] for p in transform(rec)["pinned"]} == {"none"}


def test_ci_passing(rec):
    set_suites(pinned(rec, "simulador"), [[suite(), suite(run=False, status="QUEUED", conclusion=None)]])
    assert project(transform(rec), "simulador")["ci"] == "passing"


@pytest.mark.parametrize("conclusion", ["FAILURE", "TIMED_OUT", "STARTUP_FAILURE"])
def test_ci_failing(rec, conclusion):
    set_suites(pinned(rec, "simulador"), [[suite(), suite(conclusion=conclusion)]])
    assert project(transform(rec), "simulador")["ci"] == "failing"


def test_ci_skips_commits_still_running(rec):
    set_suites(pinned(rec, "simulador"), [
        [suite(status="IN_PROGRESS", conclusion=None)],
        [],
        [suite(conclusion="FAILURE")],
    ])
    assert project(transform(rec), "simulador")["ci"] == "failing"


def test_ci_uses_only_newest_finished_commit(rec):
    set_suites(pinned(rec, "simulador"), [[suite()], [suite(conclusion="FAILURE")]])
    assert project(transform(rec), "simulador")["ci"] == "passing"


def test_ci_cancelled_is_none(rec):
    set_suites(pinned(rec, "simulador"), [[suite(conclusion="CANCELLED")]])
    assert project(transform(rec), "simulador")["ci"] == "none"


# ---------------------------------------------------------------------------
# topLanguages, recentCommits, activityExclude
# ---------------------------------------------------------------------------
def test_top_languages_real_recording(rec):
    langs = transform(rec)["topLanguages"]
    assert [l["name"] for l in langs] == ["Python", "JavaScript", "PHP"]
    assert all(isinstance(l["percent"], int) for l in langs)
    assert not {l["name"] for l in langs} & bd.EXCLUDED_LANGUAGES


def test_top_languages_top3_integer_percents_without_markup_and_forks(rec):
    for r in repo_nodes(rec):
        r["languages"]["edges"] = []
    edges = repo(rec, "simulador")["languages"]["edges"]
    for name, size in [("Go", 500), ("Rust", 300), ("Python", 150), ("Shell", 50), ("HTML", 10_000), ("SCSS", 900), ("CSS", 900)]:
        edges.append({"size": size, "node": {"name": name}})
    repo(rec, "Financial-GraphAttention")["languages"]["edges"] = [{"size": 99_999, "node": {"name": "Jupyter Notebook"}}]
    assert transform(rec)["topLanguages"] == [
        {"name": "Go", "percent": 50}, {"name": "Rust", "percent": 30}, {"name": "Python", "percent": 15}]


def test_top_languages_empty_when_no_bytes(rec):
    for r in repo_nodes(rec):
        r["languages"]["edges"] = []
    assert transform(rec)["topLanguages"] == []


def test_recent_commits_sorted_top5_without_forks(rec):
    commits = transform(rec)["recentCommits"]
    assert len(commits) == 5
    assert [c["date"] for c in commits] == sorted((c["date"] for c in commits), reverse=True)
    assert all(c["repo"] != "Financial-GraphAttention" for c in commits)
    assert set(commits[0]) == {"date", "repo", "message"}


def test_activity_exclude_absent_equals_empty():
    base = {"hiddenRepos": [], "sections": {"activity": True, "contact": True}, "cv": {"mode": "off"}}
    assert bd.load_config(json.dumps(base))["activityExclude"] == []
    assert bd.load_config(json.dumps(base)) == bd.load_config(json.dumps({**base, "activityExclude": []}))


def test_activity_exclude_absent_gives_same_data(rec):
    cfg = config()
    del cfg["activityExclude"]
    assert transform(rec, cfg) == transform(rec, config(activityExclude=[]))


def test_activity_exclude_removes_repo_only_from_activity(rec):
    data = transform(rec, config(activityExclude=["Trazabilidad-Cafe-Cauca"]))
    assert all(c["repo"] != "trazabilidad-cafe-cauca" for c in data["recentCommits"])
    assert "trazabilidad-cafe-cauca" in [p["repo"] for p in data["pinned"]]        # sigue fijado
    assert data["profile"]["publicRepos"] == 6                                      # sigue contando
    assert data["topLanguages"] != transform(rec)["topLanguages"]                   # y no aporta lenguajes


def test_activity_exclude_must_be_list_of_names():
    base = {"hiddenRepos": [], "sections": {"activity": True, "contact": True}, "cv": {"mode": "off"}}
    for bad in ("x", [""], [1], None):
        with pytest.raises(bd.BuildError, match="activityExclude"):
            bd.load_config(json.dumps({**base, "activityExclude": bad}))


# ---------------------------------------------------------------------------
# SITE_CONFIG
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("raw", [
    None,
    "",
    "{not json",
    "[]",
    '{"hiddenRepos": [], "sections": {"activity": true, "contact": true}, "cv": {"mode": "manual"}, "extra": 1}',
    '{"hiddenRepos": [], "sections": {"activity": true, "contact": true}, "cv": {"mode": "maybe"}}',
    '{"hiddenRepos": [], "sections": {"activity": true, "contact": true, "projects": true}, "cv": {"mode": "off"}}',
    '{"hiddenRepos": [], "sections": {"activity": "yes", "contact": true}, "cv": {"mode": "off"}}',
    '{"hiddenRepos": "repo", "sections": {"activity": true, "contact": true}, "cv": {"mode": "off"}}',
    '{"sections": {"activity": true, "contact": true}, "cv": {"mode": "off"}}',
])
def test_invalid_site_config(raw):
    with pytest.raises(bd.BuildError):
        bd.load_config(raw)


def test_invalid_site_config_stops_build(tmp_path, rec, monkeypatch):
    monkeypatch.setenv("SITE_CONFIG", '{"hiddenRepos": []}')
    code, out = build(tmp_path, rec)
    assert code == 1 and not out.exists()


# ---------------------------------------------------------------------------
# API caída o con errores
# ---------------------------------------------------------------------------
def test_graphql_errors_fail_fetch(rec):
    exchange(rec, "Repos")["response"] = {"data": None, "errors": [{"type": "RATE_LIMITED", "message": "x"}]}
    with pytest.raises(bd.BuildError, match="RATE_LIMITED"):
        transform(rec)


def test_graphql_errors_stop_build_and_keep_previous_site(tmp_path, rec):
    out = tmp_path / "_site"
    out.mkdir()
    (out / "previous.txt").write_text("ok")
    exchange(rec, "Pinned")["response"]["errors"] = [{"type": "FORBIDDEN", "message": "x"}]
    code, _ = build(tmp_path, rec)
    assert code == 1
    assert (out / "previous.txt").exists() and not (out / "index.html").exists()
    assert not list(tmp_path.glob("_site.tmp-*"))


def test_api_down_live_mode_exits_nonzero_without_site(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_TOKEN", FAKE_TOKEN)
    monkeypatch.setenv("SITE_CONFIG", json.dumps({"hiddenRepos": [], "sections": {"activity": True, "contact": False},
                                                  "cv": {"mode": "off"}}))

    def down(*a, **kw):
        raise urllib.error.URLError(ConnectionRefusedError())
    monkeypatch.setattr(bd.urllib.request, "urlopen", down)
    monkeypatch.setattr(bd.time, "sleep", lambda s: None)
    out = tmp_path / "_site"
    assert bd.main(["--site", str(SITE), "--out", str(out)]) == 1
    assert not out.exists()
    err = capsys.readouterr().err
    assert "error de red" in err and FAKE_TOKEN not in err


class _HTTPError(urllib.error.HTTPError):
    def __init__(self, code, body=b'{"message": "Bad credentials"}'):
        super().__init__(bd.GRAPHQL_URL, code, "err", {}, io.BytesIO(body))


def test_transport_http_error_does_not_leak_token(monkeypatch):
    calls = []

    def fail(req, timeout):
        calls.append(req)
        raise _HTTPError(401)
    monkeypatch.setattr(bd.urllib.request, "urlopen", fail)
    t = bd.UrllibTransport(FAKE_TOKEN)
    with pytest.raises(bd.BuildError) as e:
        t("Pinned", "query", {})
    assert "HTTP 401: Bad credentials" in str(e.value)
    assert FAKE_TOKEN not in str(e.value) and FAKE_TOKEN not in repr(t)
    assert len(calls) == 1                       # 4xx no se reintenta


def test_transport_retries_once_on_5xx(monkeypatch):
    calls = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def flaky(req, timeout):
        calls.append(req)
        if len(calls) == 1:
            raise _HTTPError(502, b"")
        return Resp(b'{"data": {"user": {"id": "U"}}}')
    monkeypatch.setattr(bd.urllib.request, "urlopen", flaky)
    monkeypatch.setattr(bd.time, "sleep", lambda s: None)
    body = bd.UrllibTransport(FAKE_TOKEN)("Pinned", "query", {"login": "x"})
    assert body == {"data": {"user": {"id": "U"}}}
    assert len(calls) == 2
    assert calls[0].get_header("Authorization") == f"bearer {FAKE_TOKEN}"


# ---------------------------------------------------------------------------
# Modo real (estricto) y ensamblado
# ---------------------------------------------------------------------------
def test_live_mode_uses_github_token_and_is_strict(tmp_path, monkeypatch, rec):
    patch_urllib_transport(monkeypatch, rec)
    monkeypatch.setenv("GITHUB_TOKEN", FAKE_TOKEN)
    monkeypatch.setenv("SITE_CONFIG", json.dumps({"hiddenRepos": [], "sections": {"activity": True, "contact": True},
                                                  "cv": {"mode": "off"}}))
    out = tmp_path / "_site"
    assert bd.main(["--site", str(SITE), "--out", str(out)]) == 1     # falta WEB3FORMS_KEY
    assert not out.exists()
    monkeypatch.setenv("WEB3FORMS_KEY", "public-key-123")
    assert bd.main(["--site", str(SITE), "--out", str(out)]) == 0
    html = (out / "index.html").read_text(encoding="utf-8")
    assert 'value="public-key-123"' in html
    assert published_data(out)["generatedAt"] != rec["recordedAt"]


def test_fixture_build_is_reproducible(tmp_path, rec):
    code, out = build(tmp_path, rec)
    assert code == 0
    data = published_data(out)
    assert data["generatedAt"] == rec["recordedAt"]
    expected = bd.finalize_data(transform(rec, bd.load_config(json.dumps(bd.DEV_CONFIG))),
                                bd.load_config(json.dumps(bd.DEV_CONFIG)))
    assert data == expected


def test_cv_off_removes_pdf_link_and_assets(tmp_path, rec):
    code, out = build(tmp_path, rec, {"hiddenRepos": [], "sections": {"activity": True, "contact": True},
                                      "cv": {"mode": "off"}})
    assert code == 0
    html = (out / "index.html").read_text(encoding="utf-8")
    assert "Juan-Jose-Oviedo-CV" not in html
    assert not (out / "assets" / "cv").exists()
    assert published_data(out)["cv"] == {"enabled": False}


def test_hidden_section_removed_and_renumbered(tmp_path, rec):
    code, out = build(tmp_path, rec, {"hiddenRepos": [], "sections": {"activity": False, "contact": True},
                                      "cv": {"mode": "manual"}})
    assert code == 0
    html = (out / "index.html").read_text(encoding="utf-8")
    assert 'id="activity"' not in html
    assert re.findall(r'<span class="section__num" aria-hidden="true">(\d+)</span>', html) == ["01", "02"]
    assert published_data(out)["sections"] == {"activity": False, "contact": True}


def test_script_close_tag_is_escaped_in_injected_json(tmp_path, rec):
    evil = '</script><script>alert(1)</script> & <!--'
    pinned(rec, "simulador")["description"] = evil
    code, out = build(tmp_path, rec)
    assert code == 0
    html = (out / "index.html").read_text(encoding="utf-8")
    assert "<script>alert(1)" not in html
    assert html.count("</script>") == html.count("<script")
    assert project(published_data(out), "simulador")["description"]["es"] == evil


# ---------------------------------------------------------------------------
# --probe
# ---------------------------------------------------------------------------
def _secrets(rec):
    """Textos que el diagnóstico no debe imprimir nunca."""
    out = []
    for r in pinned_nodes(rec):
        out += [r["description"], r["portfolio"]["text"], r["homepageUrl"]]
        out += [c["oid"] for c in r["defaultBranchRef"]["target"]["history"]["nodes"]]
    for r in repo_nodes(rec):
        out += [c["messageHeadline"] for c in r["defaultBranchRef"]["target"]["history"]["nodes"]]
    out.append(exchange(rec, "Pinned")["response"]["data"]["user"]["id"])
    return [s for s in out if s]


def test_probe_report_has_no_sensitive_data(rec):
    exchange(rec, "Pinned")["response"]["errors"] = [{
        "type": "FORBIDDEN", "path": ["user", "pinnedItems", "nodes", 1, "defaultBranchRef"],
        "message": "Resource not accessible by integration (simulador secret detail)"}]
    client = bd.GitHubClient(bd.FixtureTransport(rec), tolerant=True)
    text = "\n".join(bd.probe_report(client, "juovvar", {"simulador"}))
    for s in _secrets(rec):
        assert s not in text
    assert "simulador" not in text
    assert "pinned[2] (omitido)" in text
    assert "pinned[1] trazabilidad-cafe-cauca" in text
    assert "portfolio.json legible" in text and "workflowRun no" in text
    assert "FORBIDDEN en user.pinnedItems.nodes.defaultBranchRef" in text


def test_probe_reports_missing_fields(rec):
    node = pinned(rec, "simulador")
    node["portfolio"] = None
    set_suites(node, [[suite()]])
    text = "\n".join(bd.probe_report(bd.GitHubClient(bd.FixtureTransport(rec), tolerant=True), "juovvar", set()))
    assert "pinned[2] simulador: portfolio.json ausente" in text
    assert "workflowRun sí (1)" in text


def test_probe_without_known_hidden_list_prints_no_repo_names(rec):
    text = "\n".join(bd.probe_report(bd.GitHubClient(bd.FixtureTransport(rec), tolerant=True), "juovvar", None))
    for r in repo_nodes(rec):
        assert r["name"].lower() not in text.lower()
    assert text.count("(omitido)") == 3


def test_probe_cli_does_not_print_token_or_names_without_config(monkeypatch, rec, capsys):
    patch_urllib_transport(monkeypatch, rec)
    monkeypatch.setenv("GITHUB_TOKEN", FAKE_TOKEN)
    assert bd.main(["--probe"]) == 0
    out = capsys.readouterr()
    assert "Token: GITHUB_TOKEN" in out.out and "SITE_CONFIG: ausente" in out.out
    assert FAKE_TOKEN not in out.out + out.err
    assert "trazabilidad" not in out.out
    for s in _secrets(rec):
        assert s not in out.out


def test_probe_cli_with_site_config_omits_only_hidden(monkeypatch, rec, capsys):
    patch_urllib_transport(monkeypatch, rec)
    monkeypatch.setenv("GITHUB_TOKEN", FAKE_TOKEN)
    monkeypatch.setenv("SITE_CONFIG", json.dumps({"hiddenRepos": ["simulador"], "cv": {"mode": "off"},
                                                  "sections": {"activity": True, "contact": True}}))
    assert bd.main(["--probe"]) == 0
    out = capsys.readouterr().out
    assert "SITE_CONFIG: válido" in out
    assert "pinned[1] trazabilidad-cafe-cauca" in out and "pinned[2] (omitido)" in out
    assert "simulador" not in out


def test_probe_needs_a_token():
    assert bd.main(["--probe"]) == 1
