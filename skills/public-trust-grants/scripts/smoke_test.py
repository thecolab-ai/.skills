#!/usr/bin/env python3
import json
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"


def run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI)] + args,
        capture_output=True,
        text=True,
        cwd=str(SKILL_DIR),
        timeout=40,
    )


def test(name: str, fn) -> bool:
    try:
        ok = fn()
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")
        return ok
    except subprocess.TimeoutExpired:
        print(f"[SKIP] {name}: upstream timed out")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] {name}")
        print(f"  error: {exc}")
        return False


def upstream_skip(result: subprocess.CompletedProcess[str]) -> bool:
    if result.returncode == 2 and "upstream_unavailable" in result.stderr and "HTTP 400" not in result.stderr:
        print("  [SKIP] live upstream unavailable")
        return True
    return False


def test_help() -> bool:
    result = run(["--help"])
    return result.returncode == 0 and "Public Trust" in result.stdout


def test_grant_fixture() -> bool:
    import importlib.util

    spec = importlib.util.spec_from_file_location("public_trust_grants_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    record = module.normalise_hit(
        {
            "title": "Synthetic Community Grant",
            "uri": "/grants/synthetic-community-grant/",
            "grant_type": ["Organisation"],
            "grants_regions": ["Nationwide"],
            "sectors": ["Community"],
            "applications_open_now": 1,
            "objectID": "synthetic-1",
        }
    )
    assert record["source_url"] == "https://www.publictrust.co.nz/grants/synthetic-community-grant/"
    assert record["applications_open_now"] is True
    assert record["regions"] == ["Nationwide"]

    # Algolia filter values with spaces/apostrophes/quotes must be quoted & escaped.
    import argparse
    ns = argparse.Namespace(type="organisation", region="Bay of Plenty", sector='Arts & "Culture"', open_now=True)
    expr = module.build_filters(ns)
    assert expr == 'grant_type:"organisation" AND grants_regions:"Bay of Plenty" AND sectors:"Arts & \\"Culture\\"" AND applications_open_now:true', expr

    # Config extraction accepts both JS-object and JSON-quoted forms.
    assert module._extract_config_value('{"algoliaAppId": "00GCMOPT4B"}', "algoliaAppId") == "00GCMOPT4B"
    assert module._extract_config_value('algoliaAppId:"00GCMOPT4B"', "algoliaAppId") == "00GCMOPT4B"

    # Detail HTML parser unescapes h1 entities and preserves apostrophes in meta description.
    parsed_detail = module.parse_detail_html(
        '<html><head><meta content="Children\'s &amp; Youth Trust" name="description"></head>'
        '<body><nav>Skip</nav><h1>Arts &amp; Culture Grant</h1><p>Supporting NZ communities.</p></body></html>',
        "https://www.publictrust.co.nz/grants/arts-and-culture/",
        max_chars=5000,
    )
    assert parsed_detail["title"] == "Arts & Culture Grant", parsed_detail
    assert parsed_detail["description"] == "Children's & Youth Trust", parsed_detail
    assert "Supporting NZ communities." in parsed_detail["text"]
    assert "Skip" not in parsed_detail["text"]

    # command_facets loads /grants/ config once even across multiple Algolia pages.
    config_calls = []
    orig_load = module.load_config
    orig_fetch_json = module.fetch_json
    try:
        def fake_load(timeout=10):
            config_calls.append(timeout)
            return {
                "app_id": module.ALGOLIA_APP_ID,
                "api_key": "synthetic",
                "index": "idx",
                "alphabetical_index": "idx_alpha",
            }
        def fake_algolia(_url, payload, _app, _key, timeout=10):
            return {"nbPages": 2, "hits": [{"grant_type": ["Organisation"], "grants_regions": ["Bay of Plenty"], "sectors": [], "applications_open_now": True}]}
        module.load_config = fake_load
        module.fetch_json = fake_algolia
        res = module.command_facets(argparse.Namespace(timeout=10))
        assert len(config_calls) == 1, f"expected 1 config load, got {len(config_calls)}"
        assert res["total_sampled"] == 2
    finally:
        module.load_config = orig_load
        module.fetch_json = orig_fetch_json

    print("[PASS] fixture Public Trust Algolia hit, filter quoting, config reuse, and detail HTML parsing")
    return True


def test_multiword_region_live() -> bool:
    result = run(["search", "--region", "Bay of Plenty", "--limit", "2", "--json"])
    if upstream_skip(result):
        return True
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:300]}")
        return False
    data = json.loads(result.stdout)
    return isinstance(data.get("grants"), list) and "total" in data


def test_search_json() -> bool:
    result = run(["search", "community", "--type", "organisation", "--limit", "3", "--json"])
    if upstream_skip(result):
        return True
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:300]}")
        return False
    data = json.loads(result.stdout)
    grants = data.get("grants")
    return isinstance(grants, list) and len(grants) <= 3 and "total" in data


def test_facets_json() -> bool:
    result = run(["facets", "--json"])
    if upstream_skip(result):
        return True
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:300]}")
        return False
    data = json.loads(result.stdout)
    facets = data.get("facets")
    return isinstance(facets, dict) and "grant_type" in facets


def test_bad_filter_edge_case() -> bool:
    result = run(["search", "unlikely-no-result-query-zzzzzz", "--limit", "2", "--json"])
    if upstream_skip(result):
        return True
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:300]}")
        return False
    data = json.loads(result.stdout)
    return isinstance(data.get("grants"), list) and data.get("total") == 0


results = [
    test("--help exits 0", test_help),
    test("fixture grant search result parser", test_grant_fixture),
    test("search returns grants JSON", test_search_json),
    test("search multi-word region returns grants JSON", test_multiword_region_live),
    test("facets returns grant_type facet", test_facets_json),
    test("no-result search returns empty list", test_bad_filter_edge_case),
]

if all(results):
    print("[PASS] live smoke assertions completed")
    sys.exit(0)
print(f"{results.count(False)} test(s) failed.")
sys.exit(1)
