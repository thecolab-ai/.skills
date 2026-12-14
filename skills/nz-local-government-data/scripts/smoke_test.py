#!/usr/bin/env python3
"""Live read-only smoke tests for the nz-local-government-data skill."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"


def run(args: list[str], timeout: int = 45) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI)] + args,
        capture_output=True,
        text=True,
        cwd=str(SKILL_DIR),
        timeout=timeout,
    )


def test(name: str, fn) -> bool:
    try:
        ok = fn()
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")
        return ok
    except Exception as exc:
        print(f"[FAIL] {name}")
        print(f"  error: {exc}")
        return False


def json_cmd(args: list[str]) -> dict:
    result = run(args + ["--json"])
    if result.returncode != 0:
        # Upstream public sources can be flaky; make network failures visible but non-fatal.
        if any(token in result.stderr.lower() for token in ("timed out", "http 5", "failed fetching", "urlopen error")):
            print(f"  SKIP upstream/network error for {' '.join(args)}: {result.stderr[:240]}")
            return {"_skipped": True}
        raise AssertionError(f"command failed: {result.stderr[:500]}")
    return json.loads(result.stdout)


results: list[bool] = []


def test_link_fixture() -> bool:
    import argparse
    import contextlib
    import importlib.util
    import io
    from unittest.mock import patch

    spec = importlib.util.spec_from_file_location("nz_local_government_data_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    parser = module.LinkParser()
    parser.feed('<a href="reports/performance.xlsx">  Council <strong>performance</strong> workbook </a>')
    assert parser.links == [{"href": "reports/performance.xlsx", "label": "Council performance workbook"}]
    assert module.normalise_url("reports/performance.xlsx", "https://www.localcouncils.govt.nz/local-government/") == "https://www.localcouncils.govt.nz/local-government/reports/performance.xlsx"
    # Fail closed on downloads fetch error instead of returning empty [] with exit 0
    with patch.object(module, "fetch_text", side_effect=RuntimeError("failed fetching index")):
        try:
            module.cmd_downloads(argparse.Namespace(format=None, limit=10, timeout=5, json=True))
        except RuntimeError:
            pass
        else:
            raise AssertionError("cmd_downloads must fail closed on fetch error")
    # Preview loop must not attach resource 2 metadata onto resource 1's preview_error
    fake_stats = {
        "source": "data.govt.nz CKAN",
        "source_url": "https://catalogue.data.govt.nz/api/3/action/package_search",
        "query": "local authority statistics",
        "filter_query": "organization:stats-nz",
        "count": 1,
        "datasets": [
            {
                "name": "ds-1",
                "title": "Dataset 1",
                "resources": [
                    {"id": "r1", "name": "Broken CSV", "format": "CSV", "url": "https://example.invalid/a.csv"},
                    {"id": "r2", "name": "Summary PDF", "format": "PDF", "url": "https://example.invalid/b.pdf"},
                ],
            }
        ],
    }
    out = io.StringIO()
    with patch.object(module, "stats_datasets", return_value=fake_stats), \
            patch.object(module, "preview_csv_url", side_effect=RuntimeError("csv failed")), \
            contextlib.redirect_stdout(out):
        module.cmd_local_authority_stats(argparse.Namespace(council=None, query=None, limit=5, preview=3, timeout=5, json=True))
    preview = json.loads(out.getvalue())["preview"]
    assert preview["status"] == "preview_error" and preview["resource"] == "Broken CSV", f"unexpected preview: {preview}"
    # ckan_get must wrap invalid JSON as RuntimeError instead of crashing with JSONDecodeError
    with patch.object(module, "fetch_bytes", return_value=(b"<html>bad</html>", "https://catalogue.data.govt.nz/", "text/html")):
        try:
            module.ckan_get("package_search", {"q": "rates"})
        except RuntimeError:
            pass
        else:
            raise AssertionError("ckan_get must raise RuntimeError on invalid JSON")
    # ckan_get must fail closed on null/non-dict result instead of returning empty {}
    with patch.object(module, "fetch_bytes", return_value=(b'{"success": true, "result": null}', "https://catalogue.data.govt.nz/", "application/json")):
        try:
            module.ckan_get("package_search", {"q": "rates"})
        except RuntimeError:
            pass
        else:
            raise AssertionError("ckan_get must fail closed on null result")
    # resolve_metric_column must match hyphenated aliases against future-year columns
    assert module.resolve_metric_column("land-area", ["Council", "Land area for 2027 (km²)"]) == "Land area for 2027 (km²)"
    # Negative/zero --limit must fail closed before hitting network
    bad_limit = run(["downloads", "--limit", "0", "--json"])
    assert bad_limit.returncode == 2
    print("[PASS] fixture local-government source-link, fail-closed downloads, preview loop, and metric alias checks")
    return True


results.append(test("fixture source link parser", test_link_fixture))


def test_help() -> bool:
    result = run(["--help"])
    return result.returncode == 0 and "datasets" in result.stdout and "councils" in result.stdout


results.append(test("--help exits 0", test_help))


def test_datasets_discovery() -> bool:
    data = json_cmd(["datasets", "--limit", "3"])
    if data.get("_skipped"):
        return True
    return data.get("kind") == "datasets" and len(data.get("sources", [])) >= 4 and "stats_nz" in data


results.append(test("live datasets discovers official sources", test_datasets_discovery))


def test_performance_preview() -> bool:
    data = json_cmd(["performance-metrics", "--limit", "2"])
    if data.get("_skipped"):
        return True
    records = data.get("records", [])
    return data.get("kind") == "performance-metrics" and data.get("record_count", 0) >= 70 and records and "Council" in records[0]


results.append(test("live performance-metrics previews DIA workbook", test_performance_preview))


def test_council_filter() -> bool:
    data = json_cmd(["councils", "--query", "Auckland"])
    if data.get("_skipped"):
        return True
    councils = data.get("councils", [])
    return bool(councils) and any("Auckland" in c.get("name", "") for c in councils)


results.append(test("live councils filters Auckland", test_council_filter))


def test_compare_edge_case() -> bool:
    result = run(["compare", "--metric", "not-a-real-metric", "--councils", "Auckland", "--json"])
    if result.returncode != 0 and any(token in result.stderr.lower() for token in ("timed out", "http 5", "failed fetching", "urlopen error")):
        print(f"  SKIP upstream/network error for compare: {result.stderr[:240]}")
        return True
    return result.returncode != 0 and "unknown metric" in result.stderr


results.append(test("contract compare rejects unknown metric", test_compare_edge_case))

if all(results):
    print("[PASS] live smoke assertions completed")
    sys.exit(0)

print(f"{results.count(False)} test(s) failed.")
sys.exit(1)
