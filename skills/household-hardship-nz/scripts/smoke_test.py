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
        timeout=120,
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


def test_fixture_estimate():
    import io
    import zipfile

    spec = importlib.util.spec_from_file_location("household_hardship_cli", CLI)
    cli = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)
    row = {"Households": "12,345", "LCI": "11,000", "UCI": "13,600", "RSE": "4.2", "Flag": ""}
    result = cli.serialize_estimate(row, {"region": "Region"})
    assert result["households"] == 12345 and result["rse_percent"] == 4.2 and result["flag"] is None

    # Regression: macrons must fold to ASCII letters, not be deleted.
    assert cli.norm("Māori") == "maori", f"macron deleted: {cli.norm('Māori')!r}"
    assert cli.norm("Manawatū-Whanganui") == "manawatuwhanganui", cli.norm("Manawatū-Whanganui")
    eth_rows = [{"Ethnicity": "Māori", "Households": "50000"}, {"Ethnicity": "European", "Households": "100000"}]
    matched = cli.filter_rows(eth_rows, "Ethnicity", "Maori")
    assert len(matched) == 1 and matched[0]["Ethnicity"] == "Māori"
    reg_rows = [{"Region": "Manawatū-Whanganui", "Households": "10000"}]
    assert len(cli.filter_rows(reg_rows, "Region", "manawatu")) == 1

    # Regression: ZIP CSV with missing required columns must fail closed.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("t2a_hardship_rc.csv", "WrongCol,Other\n1,2\n")
    try:
        cli.parse_zip_csv(buf.getvalue(), "t2a_hardship_rc.csv", "https://catalogue.data.govt.nz/test.zip", required_columns={"Region", "Hardship", "Households"})
    except SystemExit:
        pass
    else:
        raise AssertionError("missing CSV columns must fail closed")

    # Regression: conflicting grouping flags and invalid thresholds fail before network.
    bad_group = run(["hardship", "--region", "auckland", "--ethnicity", "maori", "--json"])
    assert bad_group.returncode == 2, (bad_group.returncode, bad_group.stderr)
    bad_thresh = run(["affordability", "--threshold", "99", "--json"])
    assert bad_thresh.returncode == 2, (bad_thresh.returncode, bad_thresh.stderr)
    return True


results.append(test("fixture Stats NZ estimate normalization, macron folding, and schema/input guards", test_fixture_estimate))


def test_fixture_ckan_schema_validation():
    import argparse
    import io
    from contextlib import redirect_stderr
    from unittest import mock

    spec = importlib.util.spec_from_file_location("household_hardship_cli_schema", CLI)
    cli = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)

    # Null or non-object CKAN `result` must exit 6 (never crash with AttributeError).
    for bad_payload in (
        {"success": True, "result": None},
        {"success": True, "result": ["not-an-object"]},
        {"success": True, "result": "bad"},
        {"success": True, "result": {}},
        {"success": True, "result": {"resources": None}},
        {"success": True, "result": {"resources": "not-a-list"}},
    ):
        with mock.patch.object(cli.nzfetch, "fetch_json", return_value=bad_payload):
            err_buf = io.StringIO()
            try:
                with redirect_stderr(err_buf):
                    cli.resource_url(cli.DEFAULT_DATASET, cli.RESOURCE_HOUSEHOLDS)
            except SystemExit as exc:
                assert exc.code == 6, f"expected exit 6 for {bad_payload!r}, got {exc.code!r}"
            else:
                raise AssertionError(f"expected SystemExit(6) for {bad_payload!r}")

    # Missing or non-list `results` in package_search must exit 6.
    search_args = argparse.Namespace(query="wellbeing", limit=5, json=True)
    for bad_search in (
        {"success": True, "result": None},
        {"success": True, "result": {}},
        {"success": True, "result": {"results": None}},
    ):
        with mock.patch.object(cli.nzfetch, "fetch_json", return_value=bad_search):
            err_buf = io.StringIO()
            try:
                with redirect_stderr(err_buf):
                    cli.cmd_search(search_args)
            except SystemExit as exc:
                assert exc.code == 6, f"expected exit 6 for search {bad_search!r}, got {exc.code!r}"
            else:
                raise AssertionError(f"expected SystemExit(6) for search {bad_search!r}")

    # Valid CKAN package response still resolves resource URL.
    good_pkg = {
        "success": True,
        "result": {
            "resources": [
                {"name": "Household - Income series", "url": "https://catalogue.data.govt.nz/test.zip"},
            ]
        },
    }
    with mock.patch.object(cli.nzfetch, "fetch_json", return_value=good_pkg):
        assert cli.resource_url(cli.DEFAULT_DATASET, cli.RESOURCE_HOUSEHOLDS) == "https://catalogue.data.govt.nz/test.zip"

    return True


results.append(test("fixture CKAN null/non-object result and invalid resources exit 6", test_fixture_ckan_schema_validation))


def test_help():
    return run(["--help"]).returncode == 0


results.append(test("--help exits 0", test_help))


def is_network_outage(stderr: str) -> bool:
    low = stderr.lower()
    return any(
        marker in low
        for marker in ("network error", "blocked after", "timed out", "http 403", "http 429", "http 5")
    )


def _estimates(args, group_key):
    result = run(args)
    if result.returncode != 0:
        if is_network_outage(result.stderr):
            print(f"[SKIP] CKAN/Stats NZ upstream unavailable for {' '.join(args)}: {result.stderr.strip()[:200]}")
            raise SystemExit(0)
        print(f"  stderr: {result.stderr[:200]}")
        return None
    data = json.loads(result.stdout)
    estimates = data.get("estimates")
    if not isinstance(estimates, list) or not estimates:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected non-empty estimates[]")
        return None
    first = estimates[0]
    if group_key not in first:
        print(f"  Expected '{group_key}' in estimate: {first}")
        return None
    return estimates


def test_hardship_region():
    estimates = _estimates(["hardship", "--region", "auckland", "--json"], "region")
    if estimates is None:
        return False
    if not any(e.get("households") is not None for e in estimates):
        print("  Expected at least one households count")
        return False
    return True


results.append(test("live hardship --region auckland returns estimates", test_hardship_region))


def test_hardship_ethnicity():
    estimates = _estimates(["hardship", "--ethnicity", "--json"], "ethnicity")
    return estimates is not None


results.append(test("live hardship --ethnicity returns estimates", test_hardship_ethnicity))


def test_affordability_lowincome():
    estimates = _estimates(
        ["affordability", "--ethnicity", "--threshold", "30", "--lowincome", "--json"],
        "ethnicity",
    )
    if estimates is None:
        return False
    if not all("More than 30%" == e.get("affordability") for e in estimates):
        print("  Expected all rows at the 30% threshold")
        return False
    return True


results.append(test("live affordability --lowincome --threshold 30 filters rows", test_affordability_lowincome))


def test_gini():
    result = run(["gini", "--region", "auckland", "--json"])
    if result.returncode != 0:
        if is_network_outage(result.stderr):
            print(f"[SKIP] CKAN/Stats NZ upstream unavailable for gini: {result.stderr.strip()[:200]}")
            raise SystemExit(0)
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    est = (data.get("estimates") or [{}])[0]
    if not isinstance(est.get("gini"), (int, float)):
        print(f"  Expected numeric gini, got: {est}")
        return False
    return True


results.append(test("live gini --region auckland returns numeric gini", test_gini))


def test_search():
    result = run(["search", "warm and dry", "--json"])
    if result.returncode != 0:
        if is_network_outage(result.stderr):
            print(f"[SKIP] CKAN/Stats NZ upstream unavailable for search: {result.stderr.strip()[:200]}")
            raise SystemExit(0)
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("datasets"), list):
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected datasets[] in search response")
        return False
    return True


results.append(test("live search returns datasets list", test_search))


def test_bad_region_fails():
    result = run(["hardship", "--region", "nowhere", "--json"])
    if result.returncode == 0:
        print("  Expected non-zero exit for unknown region")
        return False
    if is_network_outage(result.stderr):
        print(f"[SKIP] CKAN/Stats NZ upstream unavailable for bad-region check: {result.stderr.strip()[:200]}")
        raise SystemExit(0)
    return True


results.append(test("live unknown region exits non-zero", test_bad_region_fails))

if all(results):
    print("[PASS] live smoke assertions completed")
    sys.exit(0)
else:
    print(f"{results.count(False)} test(s) failed.")
    sys.exit(1)
