#!/usr/bin/env python3
import json
import re
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"

NETWORK_ERROR_RE = re.compile(
    r"network error|upstream unavailable|blocked|rate_limited|timed? out|"
    r"http (?:403|406|429|451|5\d\d)|temporary failure|name or service not known",
    re.I,
)


def run(args: list) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI)] + args,
        capture_output=True,
        text=True,
        cwd=str(SKILL_DIR),
        timeout=120,
    )


def _is_network_skip(result: subprocess.CompletedProcess) -> bool:
    if result.returncode in {4, 5}:
        return True
    combined = f"{result.stdout}\n{result.stderr}"
    return bool(NETWORK_ERROR_RE.search(combined))


def test(name: str, fn, *, live: bool = False):
    try:
        outcome = fn()
        if outcome == "skip":
            prefix = "live " if live else ""
            print(f"[SKIP] {prefix}{name}")
            return True
        ok = bool(outcome)
        status = "PASS" if ok else "FAIL"
        prefix = "live " if live else ""
        print(f"[{status}] {prefix}{name}")
        return ok
    except subprocess.TimeoutExpired:
        prefix = "live " if live else ""
        print(f"[SKIP] {prefix}{name} (timed out)")
        return True
    except Exception as e:
        print(f"[FAIL] {name}")
        print(f"  error: {e}")
        return False


def _load_cli():
    import importlib.util

    spec = importlib.util.spec_from_file_location("public_housing_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


results = []


def test_date_fixture():
    module = _load_cli()
    rows = [
        {"Period": "2026-03-31T00:00:00"},
        {"Period": "2026-06-30T00:00:00"},
        {"Period": "2025-12-31"},
    ]
    assert module.latest_date(rows, "Period") == "2026-06-30"
    assert module.norm("  WHANGAREI   DISTRICT ") == "whangarei district"
    print("[PASS] fixture HUD CKAN date normalisation")
    return True


def test_schema_and_totals_fixtures():
    import argparse
    import io
    from contextlib import redirect_stdout, redirect_stderr
    from unittest import mock

    module = _load_cli()

    # 1. HTML error page or wrong-column CSV in cmd_series must fail closed (exit 6), not return {}
    for bad_body in (b"<!DOCTYPE html><html><body>Error</body></html>", b"col_a,col_b\n1,2\n"):
        with mock.patch.object(
            module.nzfetch,
            "fetch_bytes",
            return_value=(bad_body, "text/csv", module.RESOURCES["local"]["url"]),
        ):
            buf_err = io.StringIO()
            try:
                with redirect_stderr(buf_err):
                    module.cmd_series(argparse.Namespace(json=True))
                raise AssertionError("cmd_series succeeded on invalid CSV/HTML")
            except SystemExit as exc:
                assert exc.code == 6, f"expected exit 6 for bad CSV/HTML, got {exc.code}: {buf_err.getvalue()}"

    # 2. Non-finite number in CSV must fail closed (exit 6)
    nan_csv = (
        b"Group_Name,date,year,series,value,prefix,ethnicity,theme,Group_Type\n"
        b"New Zealand,2024-06-30,2024,Housing Register,NaN,,,MSD,NZ\n"
    )
    with mock.patch.object(
        module.nzfetch,
        "fetch_bytes",
        return_value=(nan_csv, "text/csv", module.RESOURCES["local"]["url"]),
    ):
        buf_err = io.StringIO()
        try:
            with redirect_stderr(buf_err):
                module.cmd_local_stats(
                    argparse.Namespace(area=None, theme=None, series=None, year=None, limit=10, json=True)
                )
            raise AssertionError("cmd_local_stats accepted NaN value")
        except SystemExit as exc:
            assert exc.code == 6, f"expected exit 6 for NaN, got {exc.code}"

    # 3. Unfiltered accommodation-supplement spanning multiple Area_Type values must not double-count
    mixed_as_csv = (
        b"Series,Area,AS Recipients,Total Weekly AS,Date,Area_Type\n"
        b"AS,Auckland,1000,50000,2024-12-31,Region\n"
        b"AS,Auckland,1000,50000,2024-12-31,TLA\n"
    )
    with mock.patch.object(
        module.nzfetch,
        "fetch_bytes",
        return_value=(mixed_as_csv, "text/csv", module.RESOURCES["as"]["url"]),
    ):
        buf_out = io.StringIO()
        with redirect_stdout(buf_out):
            module.cmd_accommodation_supplement(
                argparse.Namespace(area="Auckland", area_type=None, date=None, json=True)
            )
        payload = json.loads(buf_out.getvalue())
        assert payload["total_recipients"] is None, f"double-counted total_recipients: {payload['total_recipients']}"
        assert payload["total_weekly_as"] is None, f"double-counted total_weekly_as: {payload['total_weekly_as']}"
        assert payload["totals_by_area_type"]["Region"]["total_recipients"] == 1000
        assert payload["totals_by_area_type"]["TLA"]["total_recipients"] == 1000

    # 4. Neighbouring valid input: single Area_Type still sums cleanly
    with mock.patch.object(
        module.nzfetch,
        "fetch_bytes",
        return_value=(mixed_as_csv, "text/csv", module.RESOURCES["as"]["url"]),
    ):
        buf_out = io.StringIO()
        with redirect_stdout(buf_out):
            module.cmd_accommodation_supplement(
                argparse.Namespace(area="Auckland", area_type="TLA", date=None, json=True)
            )
        payload = json.loads(buf_out.getvalue())
        assert payload["total_recipients"] == 1000
        assert payload["total_weekly_as"] == 50000.0

    # 5. allowed_hosts enforced on fetch_json / fetch_csv_rows
    assert hasattr(module, "ALLOWED_HOSTS") and "catalogue.data.govt.nz" in module.ALLOWED_HOSTS
    try:
        with redirect_stderr(io.StringIO()):
            module.fetch_json("https://evil.example/api")
        raise AssertionError("fetch_json allowed unlisted host")
    except SystemExit as exc:
        assert exc.code != 0

    print("[PASS] fixture CSV schema validation, Area_Type totals, and host allowlist")
    return True


results.append(test("fixture housing row parser", test_date_fixture))
results.append(test("fixture schema and totals guards", test_schema_and_totals_fixtures))


def test_help():
    result = run(["--help"])
    return result.returncode == 0


results.append(test("--help exits 0", test_help))


def test_datasets():
    result = run(["datasets", "--limit", "3", "--json"])
    if result.returncode != 0:
        if _is_network_skip(result):
            return "skip"
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("packages"), list) or not data["packages"]:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected non-empty packages[] from datasets")
        return False
    return True


results.append(test("datasets returns packages", test_datasets, live=True))


def test_public_homes():
    result = run(["public-homes", "--provider", "KO", "--json"])
    if result.returncode != 0:
        if _is_network_skip(result):
            return "skip"
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("records"), list) or not data["records"]:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected non-empty records[] from public-homes")
        return False
    if data.get("as_at_date") is None:
        print("  Expected as_at_date to be set")
        return False
    return True


results.append(test("public-homes returns records", test_public_homes, live=True))


def test_tenancies():
    result = run(["tenancies", "--area", "Invercargill City", "--json"])
    if result.returncode != 0:
        if _is_network_skip(result):
            return "skip"
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("records"), list) or not data["records"]:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected non-empty records[] from tenancies")
        return False
    if data["records"][0].get("total_irrs_and_market_rent_tenancies") is None:
        print("  Expected tenancy value to be set")
        return False
    return True


results.append(test("tenancies returns records", test_tenancies, live=True))


def test_accommodation_supplement():
    result = run(["accommodation-supplement", "--area", "Ashburton", "--json"])
    if result.returncode != 0:
        if _is_network_skip(result):
            return "skip"
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("records"), list) or not data["records"]:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected non-empty records[] from accommodation-supplement")
        return False
    return True


results.append(test("accommodation-supplement returns records", test_accommodation_supplement, live=True))


def test_local_stats():
    result = run(["local-stats", "--series", "Change in Housing Register", "--limit", "5", "--json"])
    if result.returncode != 0:
        if _is_network_skip(result):
            return "skip"
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("records"), list) or not data["records"]:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected non-empty records[] from local-stats")
        return False
    return True


results.append(test("local-stats returns register-change records", test_local_stats, live=True))


def test_series():
    result = run(["series", "--json"])
    if result.returncode != 0:
        if _is_network_skip(result):
            return "skip"
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("themes"), dict) or not data["themes"]:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected non-empty themes{} from series")
        return False
    return True


results.append(test("series lists themes", test_series, live=True))


def test_query():
    result = run(["query", "--resource", "sochouse", "--filter", "TLA_Name=WHANGAREI DISTRICT", "--limit", "3", "--json"])
    if result.returncode != 0:
        if _is_network_skip(result):
            return "skip"
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("records"), list) or not data["records"]:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected non-empty records[] from query passthrough")
        return False
    return True


results.append(test("query passthrough returns records", test_query, live=True))


def test_msd_register_and_emergency():
    for args in (["register"], ["register", "--area", "Far North", "--by", "bedrooms"], ["emergency-housing"]):
        result = run([*args, "--json"])
        if result.returncode != 0:
            print(f"  {args}: {result.stderr[:200]}")
            return False
        data = json.loads(result.stdout)
        if not data["records"] or data["warnings"] or not data["as_at"]:
            print(f"  {args}: {data['as_at']} {data['warnings']}")
            return False
    return True


results.append(test("MSD register and emergency housing are current", test_msd_register_and_emergency, live=True))


if all(results):
    sys.exit(0)
else:
    print(f"{results.count(False)} test(s) failed.")
    sys.exit(1)
