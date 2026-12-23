#!/usr/bin/env python3
"""Deterministic repository contract test and parser fixture checks for biosecurity-nz."""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import importlib.util
import io
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402
import nzfetch  # noqa: E402

spec = importlib.util.spec_from_file_location("biosecurity_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def assert_raises(exc_type, fn, label: str) -> Exception:
    try:
        fn()
    except exc_type as exc:
        return exc
    raise AssertionError(f"{label}: expected {exc_type.__name__}")


def fixture_checks() -> None:
    # 1. fetch_json must ask for JSON, pass allowed_hosts, and not let nzfetch call any web page a block
    seen: list[dict] = []
    original_fetch = nzfetch.fetch_bytes

    def fake_fetch(url, **kwargs):
        seen.append({"url": url, **kwargs})
        return b'{"data": [], "recordsTotal": 0, "recordsFiltered": 0}', "application/json", url

    nzfetch.fetch_bytes = fake_fetch
    try:
        cli.fetch_json(cli.ONZPR_BASE + "/pest-api.php?method=GetTableDataAjax")
    finally:
        nzfetch.fetch_bytes = original_fetch

    assert len(seen) == 1
    assert seen[0].get("expect_json") is False and seen[0]["accept"] == "application/json", seen[0]
    allowed = seen[0].get("allowed_hosts")
    assert allowed and "onzpr.mpi.govt.nz" in allowed and "piersearch.mpi.govt.nz" in allowed, f"missing allowed_hosts: {allowed!r}"

    # 2. cmd_import_requirements must NOT swallow HTTP 500 / timeout SkillErrors as not_found
    original_pier = cli.pier_api
    cli.pier_api = lambda path: (_ for _ in ()).throw(cli.SkillError("HTTP 503 upstream failure"))
    try:
        assert_raises(
            cli.SkillError,
            lambda: cli.cmd_import_requirements(argparse.Namespace(commodity="Apple", commodity_type_id=None, country=None, limit=5)),
            "upstream 5xx must propagate as SkillError, not not_found",
        )
    finally:
        cli.pier_api = original_pier

    # 2b. cmd_import_requirements fails closed on malformed PIER type group schemas
    for bad_groups in (
        [{"type": "Fresh", "names": 123}],
        [{"type": "Fresh", "names": {"id": 5, "name": "Apple"}}],
        [{"type": "Fresh", "names": "Apple"}],
        [{"type": "Fresh", "names": [123]}],
        [{"type": "Fresh", "names": [{"id": [5], "name": "Apple"}]}],
        [{"type": "Fresh", "names": [{"id": 5, "name": 99}]}],
        [{"type": 123, "names": [{"id": 5, "name": "Apple"}]}],
        ["not-a-dict"],
    ):
        cli.pier_api = lambda path, payload=bad_groups: payload
        try:
            assert_raises(
                cli.SkillError,
                lambda: cli.cmd_import_requirements(
                    argparse.Namespace(commodity="Apple", commodity_type_id=None, country=None, limit=5)
                ),
                f"malformed PIER type_groups {bad_groups!r} must raise SkillError",
            )
        finally:
            cli.pier_api = original_pier

    # 3. onzpr_table fails closed on schema drift (missing 'data' list or non-dict JSON)
    original_fetch_json = cli.fetch_json
    for bad in ([], {"error": "changed"}, {"data": "not-a-list"}):
        cli.fetch_json = lambda url, data=None, payload=bad: (payload, url)
        try:
            assert_raises(cli.SkillError, lambda: cli.onzpr_table({"SearchText": "fly"}, limit=5), f"bad ONZPR payload {bad!r}")
        finally:
            cli.fetch_json = original_fetch_json

    # 4. HTML parser fixtures: DetailParser, TableParser, parse_pest_detail, parse_import_rows, parse_requirement
    pest_html = (FIXTURES / "pest-detail.html").read_text(encoding="utf-8")
    pest = cli.parse_pest_detail(pest_html, "https://pierpestregister.mpi.govt.nz/pest-register-importing/pest-details/?id=42", "42")
    assert pest["title"] == "Bactrocera exemplaris"
    assert pest["fields"]["organism_type"] == "Insect"
    assert pest["action_upon_interception_url"] == "https://pierpestregister.mpi.govt.nz/pest-register-importing/action-upon-interception/?id=42"
    assert any("dmsdocument/12345" in link["url"] for link in pest["links"])

    import_html = (FIXTURES / "pier-import-rows.html").read_text(encoding="utf-8")
    import_rows = cli.parse_import_rows(import_html, "https://piersearch.mpi.govt.nz/importing-commodities-to-new-zealand/search-results/")
    assert len(import_rows) == 1
    assert import_rows[0]["commodity_name"] == "Apple"
    assert import_rows[0]["commodity_id"] == "777"

    req_html = (FIXTURES / "pier-requirement.html").read_text(encoding="utf-8")
    req = cli.parse_requirement(req_html, "https://piersearch.mpi.govt.nz/import-requirements/1")
    assert req["title"] == "Apple import requirement"
    assert req["fields"]["import_status"] == "Permitted with requirements"
    assert any("dmsdocument/99999" in doc["url"] for doc in req["official_documentation"])

    # 5. commodity_suggestions handles malformed JS JSON gracefully without crashing
    original_fetch_text = cli.fetch_text
    cli.fetch_text = lambda url, data=None, expect_json=False: ("commodityNameSuggestions = [invalid json];", url)
    try:
        assert cli.commodity_suggestions("apple", 5) == []
    finally:
        cli.fetch_text = original_fetch_text

    # 6. find_country_requirements catches BlockedSource on nested requirement links
    def fake_country_fetch(url, data=None, expect_json=False):
        if "ImportCountriesList" in url:
            return (
                '<table id="countryList"><tr><th>Country/Region</th><th>Import Status</th><th>Details</th></tr>'
                '<tr><td>Australia</td><td>Permitted</td><td><a href="/import-requirements/1">Details</a></td></tr></table>',
                url,
            )
        raise cli.BlockedSource(url, 403)

    cli.fetch_text = fake_country_fetch
    try:
        matches = cli.find_country_requirements(import_rows, "Australia", 5)
        assert len(matches) == 1
        assert matches[0]["requirement"]["status"] == "blocked"
    finally:
        cli.fetch_text = original_fetch_text


def restriction_checks() -> None:
    layer = json.loads((FIXTURES / "aquatic-restrictions.json").read_text(encoding="utf-8"))
    recent = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)

    def run(argv, features=None, edited=recent, error=None, cut_index=False):
        features = layer["features"] if features is None else features

        def fake(url, **_kwargs):
            if error:
                raise error
            if "/query?" not in url:
                return json.dumps({"editingInfo": {"dataLastEditDate": edited}}).encode(), "application/json", url
            rows = [] if "geometry=174.79" in url else features
            extra = {"exceededTransferLimit": True} if cut_index and "outFields=Species" in url else {}
            return json.dumps({"features": rows, **extra}).encode(), "application/json", url

        original, nzfetch.fetch_bytes = nzfetch.fetch_bytes, fake
        original_argv, sys.argv = sys.argv, ["cli.py", "restrictions", *argv, "--json"]
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                cli.main()
            code = 0
        except SystemExit as exc:
            code = exc.code
        finally:
            nzfetch.fetch_bytes, sys.argv = original, original_argv
        return code, json.loads(out.getvalue())

    code, data = run([])
    areas = {a["area"]: a for a in data["results"]}
    assert code == 0 and len(areas) == 4, data
    clam = areas["Waikato River controlled area"]
    assert clam["effective_from"] == "2023-11-24" and "Check, Clean, Dry" in clam["rules"], clam
    # One source row wraps the notice address in a browser add-on's address.
    assert areas["Hauturu Zone"]["notice_url"].startswith("https://www.mpi.govt.nz/"), areas["Hauturu Zone"]
    assert areas["Aotea - Great Barrier - Anchoring Zone"]["is_exemption_area"] is True
    assert not any("STALE" in w for w in data["meta"]["warnings"])

    code, data = run([], edited=recent - 400 * 86400000)
    assert data["meta"]["warnings"][0].startswith("STALE"), data["meta"]["warnings"]
    code, data = run(["--species", "gold clam"])
    assert {a["species"] for a in data["results"]} == {"Corbicula fluminea", "Various"}, data["results"]

    # An empty answer must never read as "no restriction applies".
    code, data = run(["--point", "-41.29,174.79"])
    assert code == 0 and data["status"] == "none_listed" and data["results"] == []
    assert "does NOT mean no restriction applies" in data["meta"]["finding_meaning"]
    code, data = run(["--point", "-41.29,174.79", "--species", "clam"], features=layer["features"])
    assert code == 2, data  # 'clam' alone is not a name in the layer or a known alias

    renamed = json.loads(json.dumps(layer["features"]).replace("Restriction_Activities", "Rules"))
    for argv, kwargs, expected in (
        (["--species", "rats"], {}, 2),
        (["--point", "174.79,-41.29"], {}, 2),
        (["--point", "x"], {}, 2),
        (["--radius-km", "5"], {}, 2),
        ([], {"features": []}, 6),
        # No species list came back, so "caulerpa" is unchecked, not unknown.
        (["--point", "-41.29,174.79", "--species", "caulerpa"], {"features": []}, 6),
        # A species list cut short cannot show that a name is missing from it.
        (["--point", "-41.29,174.79", "--species", "rats"], {"cut_index": True}, 6),
        (["--point", "-41.29,174.79", "--species", "rats"], {}, 2),
        ([], {"features": renamed}, 6),
        ([], {"edited": None}, 6),
        ([], {"error": nzfetch.Blocked("403")}, 4),
        ([], {"error": nzfetch.FetchError("HTTP 503")}, 5),
    ):
        code, data = run(argv, **kwargs)
        assert code == expected and data["error"]["code"] == expected and data["results"] == [], (argv, kwargs, code, data)
    print("[PASS] biosecurity-nz aquatic restriction checks")


if __name__ == "__main__":
    fixture_checks()
    restriction_checks()
    raise SystemExit(run_contract_test(SKILL))
