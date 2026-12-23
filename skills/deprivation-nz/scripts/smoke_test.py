#!/usr/bin/env python3
import json
import importlib.util
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"


def run(args: list) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI)] + args,
        capture_output=True,
        text=True,
        cwd=str(SKILL_DIR),
        timeout=60,
    )


def test(name: str, fn):
    try:
        ok = fn()
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}")
        return ok
    except Exception as e:
        print(f"[FAIL] {name}")
        print(f"  error: {e}")
        return False


results = []


def test_fixture_arcgis_helpers():
    spec = importlib.util.spec_from_file_location("deprivation_cli", CLI)
    cli = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)
    data = {"features": [{"attributes": {"SA12023_code": "7000000", "NZDep2023": "10"}}]}
    rows = cli.features(data)
    assert len(rows) == 1 and rows[0]["SA12023_code"] == "7000000"
    assert cli.as_int(rows[0]["NZDep2023"]) == 10 and cli.decile_band(10).startswith("most deprived")
    # Apostrophes must be doubled for SQL safety and macrons folded to ASCII.
    assert cli.like_clause("SA32023_name", "Hawke's Bay") == "UPPER(SA32023_name) LIKE UPPER('%Hawke''s Bay%')"
    assert cli.like_clause("SA22023_name", "Māngere") == "UPPER(SA22023_name) LIKE UPPER('%Mangere%')"
    return True


results.append(test("fixture ArcGIS feature and deprivation normalization", test_fixture_arcgis_helpers))


def test_fixture_missing_features_schema_error():
    import argparse
    import io
    from contextlib import redirect_stderr, redirect_stdout
    from unittest import mock

    spec = importlib.util.spec_from_file_location("deprivation_cli_schema", CLI)
    cli = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)

    # Genuine zero-match response must still return an empty list.
    assert cli.features({"features": []}) == []

    # Missing or malformed `features` must fail closed with schema error exit code 6.
    bad_payloads = [
        {},
        {"features": None},
        {"features": {}},
        {"features": "bad"},
        {"features": ["not-a-dict"]},
        {"features": [{"no_attributes": 1}]},
        [],
    ]
    for bad in bad_payloads:
        err_buf = io.StringIO()
        try:
            with redirect_stderr(err_buf):
                cli.features(bad)
        except SystemExit as exc:
            assert exc.code == 6, f"expected exit 6 for {bad!r}, got {exc.code!r}"
        else:
            raise AssertionError(f"expected SystemExit(6) for {bad!r}, got normal return")

    # End-to-end cmd_search with missing `features` must exit 6 (not empty success).
    args = argparse.Namespace(name="Auckland", level="sa2", limit=5, json=True)
    with mock.patch.object(cli.nzfetch, "fetch_json", return_value={}):
        err_buf = io.StringIO()
        try:
            with redirect_stderr(err_buf):
                cli.cmd_search(args)
        except SystemExit as exc:
            assert exc.code == 6, f"expected exit 6 for missing features in cmd_search, got {exc.code!r}"
        else:
            raise AssertionError("cmd_search returned empty success on missing 'features'")

    # Genuine zero-match cmd_search succeeds with empty results.
    out_buf = io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_json", return_value={"features": []}):
        with redirect_stdout(out_buf):
            cli.cmd_search(args)
    parsed = json.loads(out_buf.getvalue())
    assert parsed["count"] == 0 and parsed["results"] == []
    return True


results.append(test("fixture missing or malformed ArcGIS features exits 6", test_fixture_missing_features_schema_error))


def test_help():
    result = run(["--help"])
    return result.returncode == 0


results.append(test("--help exits 0", test_help))


def test_sa1():
    result = run(["sa1", "--code", "7000000", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if data.get("sa1_code") != "7000000":
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected sa1_code 7000000")
        return False
    if data.get("nzdep2023_decile") is None:
        print("  Expected nzdep2023_decile to be set")
        return False
    if data.get("population_2023") is None:
        print("  Expected population_2023 to be set")
        return False
    return True


results.append(test("sa1 returns decile and population", test_sa1))


def test_sa2():
    result = run(["sa2", "--code", "127100", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if data.get("sa2_code") != "127100":
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected sa2_code 127100")
        return False
    if data.get("average_nzdep2023_decile") is None:
        print("  Expected average_nzdep2023_decile to be set")
        return False
    return True


results.append(test("sa2 returns average decile", test_sa2))


def test_search():
    result = run(["search", "--name", "Auckland", "--level", "sa2", "--limit", "5", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("results"), list) or data.get("count", 0) < 1:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected at least one search result")
        return False
    return True


results.append(test("search returns results", test_search))


def test_search_hex_prefix_and_macron():
    # Suburbs starting with two hex digits (e.g. Bayswater -> %Ba) must not be corrupted by unencoded %.
    r_hex = run(["search", "--name", "Bayswater", "--level", "sa2", "--limit", "5", "--json"])
    if r_hex.returncode != 0:
        print(f"  Bayswater stderr: {r_hex.stderr[:200]}")
        return False
    d_hex = json.loads(r_hex.stdout)
    if not any("Bayswater" in (row.get("sa2_name") or "") for row in d_hex.get("results", [])):
        print(f"  Bayswater missing: {r_hex.stdout[:200]}")
        return False

    # Macron place names must match ASCII-stored SA2 names.
    r_mac = run(["search", "--name", "Māngere", "--level", "sa2", "--limit", "5", "--json"])
    if r_mac.returncode != 0:
        print(f"  Māngere stderr: {r_mac.stderr[:200]}")
        return False
    d_mac = json.loads(r_mac.stdout)
    if d_mac.get("count", 0) < 1:
        print(f"  Māngere empty: {r_mac.stdout[:200]}")
        return False

    # Apostrophe in SA3 region name (e.g. Hawke's Bay) must not cause SQL syntax error.
    r_apos = run(["region", "--sa3", "Hawke's Bay", "--limit", "5", "--json"])
    if r_apos.returncode != 0:
        print(f"  Hawke's Bay stderr: {r_apos.stderr[:200]}")
        return False
    d_apos = json.loads(r_apos.stdout)
    return d_apos.get("count", 0) >= 1


results.append(test("live search handles hex-prefix suburbs, macrons, and apostrophes", test_search_hex_prefix_and_macron))


def test_decile():
    result = run(["decile", "--value", "10", "--level", "sa2", "--limit", "3", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if data.get("decile") != 10 or not isinstance(data.get("results"), list):
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected decile 10 with results list")
        return False
    return True


results.append(test("decile lists areas", test_decile))


def test_region():
    result = run(["region", "--sa3", "Northcote (Auckland)", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if data.get("count", 0) < 1:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected at least one SA2 area in region")
        return False
    return True


results.append(test("region lists SA2 areas", test_region))


def test_stats():
    result = run(["stats", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if data.get("total_sa1_areas") is None or len(data.get("distribution", [])) != 10:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected total_sa1_areas and 10 deciles")
        return False
    return True


results.append(test("stats returns decile distribution", test_stats))


def test_point():
    result = run(["point", "--lat", "-36.8716", "--lon", "174.7746", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    areas = {a["level"]: a for a in json.loads(result.stdout)["areas"]}
    return areas["SA1"]["code"] == "7005557" and areas["SA2"]["name"] == "Newmarket" and areas["SA2"]["decile"] == 7


results.append(test("live point names its SA1 and SA2", test_point))


def test_bad_code():
    result = run(["sa1", "--code", "abc"])
    if result.returncode == 0:
        print("  Expected non-zero exit for invalid code")
        return False
    return True


results.append(test("invalid SA1 code exits non-zero", test_bad_code))

if all(results):
    print("[PASS] live smoke assertions completed")
    sys.exit(0)
else:
    print(f"{results.count(False)} test(s) failed.")
    sys.exit(1)
