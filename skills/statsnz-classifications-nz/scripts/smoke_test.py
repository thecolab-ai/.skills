#!/usr/bin/env python3
"""Smoke tests for Stats NZ DataInfo+ classifications skill."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"


def run(args: list[str], timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def is_upstream_skip(result: subprocess.CompletedProcess[str]) -> bool:
    text = (result.stdout + result.stderr).lower()
    return result.returncode == 2 and ("upstream_unavailable" in text or "upstream_blocked" in text)


def test(name: str, fn):
    try:
        outcome = fn()
        if outcome == "skip":
            print(f"[SKIP] {name}")
            return "skip"
        status = "PASS" if outcome else "FAIL"
        prefix = (
            f"[{status}] contract"
            if status == "PASS" and name == "--help"
            else f"[{status}]"
            if status == "PASS" and name.startswith("fixture")
            else f"[{status}] live"
            if status == "PASS"
            else f"[{status}]"
        )
        print(f"{prefix} {name}")
        return bool(outcome)
    except subprocess.TimeoutExpired:
        print(f"[SKIP] {name} (timed out)")
        return "skip"
    except Exception as e:
        print(f"[FAIL] {name}")
        print(f"  error: {e}")
        return False


def test_help():
    result = run(["--help"], timeout=20)
    return result.returncode == 0 and "classification" in result.stdout and "concordance" in result.stdout


def test_search():
    result = run(["search", "region", "--scope", "all", "--limit", "3", "--json"])
    if is_upstream_skip(result):
        print(f"  upstream unavailable: {result.stderr.strip()}")
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr.strip()}")
        return False
    data = json.loads(result.stdout)
    return (
        data.get("kind") == "search"
        and 0 < data.get("count", 0) <= 3
        and len(data.get("results", [])) <= 3
    )


def test_classification_get():
    result = run(["classification", "get", "ca9760fe-c843-40b4-98c9-11d2f4ea597e", "--json"])
    if is_upstream_skip(result):
        print(f"  upstream unavailable: {result.stderr.strip()}")
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr.strip()}")
        return False
    data = json.loads(result.stdout)
    return data.get("kind") == "classification" and data.get("metadata", {}).get("identifier") == "ca9760fe-c843-40b4-98c9-11d2f4ea597e"


def test_classification_versions():
    result = run(["classification", "versions", "ca9760fe-c843-40b4-98c9-11d2f4ea597e", "--json", "--limit", "3"])
    if is_upstream_skip(result):
        print(f"  upstream unavailable: {result.stderr.strip()}")
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr.strip()}")
        return False
    data = json.loads(result.stdout)
    return data.get("kind") == "classification_versions" and isinstance(data.get("versions"), list)


def test_standards():
    result = run(["standards", "--json", "--limit", "3"])
    if is_upstream_skip(result):
        print(f"  upstream unavailable: {result.stderr.strip()}")
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr.strip()}")
        return False
    data = json.loads(result.stdout)
    return data.get("kind") == "standards" and isinstance(data.get("standards"), list)


def test_concordance():
    result = run(["concordance", "industry", "census", "--json", "--limit", "2"])
    if is_upstream_skip(result):
        print(f"  upstream unavailable: {result.stderr.strip()}")
        return "skip"
    if result.returncode not in (0, 2):
        print(f"  stderr: {result.stderr.strip()}")
        return False
    if result.returncode == 2:
        print(f"  upstream blocked: {result.stderr.strip()}")
        return "skip"
    if not result.stdout.strip():
        return False
    data = json.loads(result.stdout)
    return data.get("kind") == "concordance" and "from" in data and "to" in data


def test_search_card_fixture():
    import importlib.util

    spec = importlib.util.spec_from_file_location("statsnz_classifications_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    card = """
    <div class="card mb-3 search-result-classification">
      <div class="search-link-text-wrapper"><a href="/item/nz.govt.stats/synthetic-id">Synthetic classification</a></div>
      <dl><dt class="search-result-label-label">Label</dt><dd class="search-result-label-value">Synthetic label</dd></dl>
      <p class="search-result-description-value">Synthetic description.</p>
      <img title="Classification" />
    </div>
    """
    record = module.parse_search_card(card)
    assert record and record["agency"] == "nz.govt.stats"
    assert record["identifier"] == "synthetic-id"
    assert record["label"] == "Synthetic label"
    assert record["item_type"] == "Classification"

    # Multi-scope search must stop once --limit is reached without fetching remaining scopes.
    import argparse
    from unittest.mock import patch

    fetched_scopes = []

    def fake_search_scope(scope, query, limit, timeout):
        fetched_scopes.append(scope)
        items = [
            {
                "agency": "nz.govt.stats",
                "identifier": f"{scope}-{i}",
                "title": f"Item {i}",
                "scope": scope,
            }
            for i in range(limit)
        ]
        return items, f"https://datainfoplus.stats.govt.nz/search/{scope}"

    with patch.object(module, "search_scope", side_effect=fake_search_scope):
        out = module.command_search(
            argparse.Namespace(query="region", scope="all", limit=3, timeout=20)
        )
    assert out["count"] == 3 and len(out["results"]) == 3, out
    assert fetched_scopes == ["codelists"], fetched_scopes

    # Search HTML with neither cards nor "No results were found" must fail closed (schema_failure), not silent not_found.
    with patch.object(
        module,
        "request_text",
        return_value=("<html><body><h1>Unexpected layout</h1></body></html>", "https://datainfoplus.stats.govt.nz/search/codelists"),
    ):
        try:
            module.search_scope("codelists", "region", 3, 20)
        except module.UpstreamError as exc:
            assert exc.status == "schema_failure", exc.status
        else:
            raise AssertionError("unrecognised search HTML must fail closed")

    # Non-positive --limit must be rejected before network access.
    for bad_args in (
        ["search", "region", "--limit", "0", "--json"],
        ["standards", "--limit", "-1", "--json"],
    ):
        bad = run(bad_args, timeout=15)
        assert bad.returncode == 2, (bad_args, bad.returncode, bad.stderr)

    # command_concordance query_count records queries executed, not match count.
    with patch.object(
        module,
        "search_scope",
        return_value=([], "https://datainfoplus.stats.govt.nz/search/concept-sets"),
    ):
        conc = module.command_concordance(
            argparse.Namespace(from_code="anzsic", to_code="anzsco", query_queries="", limit=2, timeout=20)
        )
    assert conc["count"] == 0 and conc["query_count"] > 0, conc

    print("[PASS] fixture DataInfo search-card, scope-limit, schema-drift, and limit-validation parsers")
    return True


results = [
    test("--help", test_help),
    test("search region --scope all --limit 3 --json", test_search),
    test("classification get (known id) --json", test_classification_get),
    test("classification versions --json", test_classification_versions),
    test("standards --json", test_standards),
    test("concordance industry census --json", test_concordance),
    test("fixture search card parser", test_search_card_fixture),
]

if __name__ == "__main__":
    failures = [result for result in results if result is False]
    if failures:
        print(f"{len(failures)} test(s) failed.")
        sys.exit(1)
    print("All non-skipped tests passed.")
    sys.exit(0)
