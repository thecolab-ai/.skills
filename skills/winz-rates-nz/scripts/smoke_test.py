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
        timeout=75,
    )


def is_upstream_blocked(result: subprocess.CompletedProcess[str]) -> bool:
    text = (result.stderr + "\n" + result.stdout).lower()
    return result.returncode in {2, 4, 5} and any(
        term in text
        for term in (
            "blocked",
            "incapsula",
            "timeout",
            "timed out",
            "network error",
            "upstream unavailable",
            "http 403",
            "http 429",
            "http 5",
        )
    )


def test(name: str, fn):
    try:
        outcome = fn()
        if outcome == "skip":
            print(f"[SKIP] {name} (upstream unavailable or blocked)")
            return "skip"
        status = "PASS" if outcome else "FAIL"
        prefix = (
            f"[{status}] contract"
            if status == "PASS" and name.startswith("--help")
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


results = []


def test_help():
    result = run(["--help"])
    if result.returncode != 0:
        print(result.stderr[:300])
    return result.returncode == 0 and "rates" in result.stdout and "benefits" in result.stdout


results.append(test("--help exits 0", test_help))


def test_rates_list():
    result = run(["rates", "--year", "2026", "--json"])
    if is_upstream_blocked(result):
        print(f"  stderr: {result.stderr[:300]}")
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:500]}")
        return False
    data = json.loads(result.stdout)
    payments = data.get("payments")
    if not isinstance(payments, list) or len(payments) < 5:
        print(f"  stdout: {result.stdout[:500]}")
        return False
    slugs = {p.get("slug") for p in payments}
    return "jobseeker-support" in slugs and any(p.get("tables") for p in payments)


results.append(test("rates --year 2026 --json returns payment sections", test_rates_list))


def test_rates_get():
    result = run(["rates", "get", "jobseeker-support", "--year", "2026", "--json"])
    if is_upstream_blocked(result):
        print(f"  stderr: {result.stderr[:300]}")
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:500]}")
        return False
    data = json.loads(result.stdout)
    return data.get("slug") == "jobseeker-support" and isinstance(data.get("tables"), list) and len(data["tables"]) >= 1


results.append(test("rates get jobseeker-support returns tables", test_rates_get))


def test_rates_home_help_headers():
    result = run(["rates", "--year", "2026", "get", "home-help", "--json"])
    if is_upstream_blocked(result):
        print(f"  stderr: {result.stderr[:300]}")
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:500]}")
        return False
    data = json.loads(result.stdout)
    tables = data.get("tables") or []
    return bool(tables and tables[0].get("rows") and "Rate per hour, before tax" in tables[0]["rows"][0])


results.append(test("rates --year 2026 get home-help preserves column header", test_rates_home_help_headers))


def test_benefits_list():
    result = run(["benefits", "list", "--json"])
    if is_upstream_blocked(result):
        print(f"  stderr: {result.stderr[:300]}")
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:500]}")
        return False
    data = json.loads(result.stdout)
    benefits = data.get("benefits")
    if not isinstance(benefits, list) or len(benefits) < 10:
        print(f"  stdout: {result.stdout[:500]}")
        return False
    return any(b.get("slug") == "accommodation-supplement" for b in benefits)


results.append(test("benefits list --json returns A-Z benefit pages", test_benefits_list))


def test_benefit_get():
    result = run(["benefits", "get", "accommodation-supplement", "--json"])
    if is_upstream_blocked(result):
        print(f"  stderr: {result.stderr[:300]}")
        return "skip"
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:500]}")
        return False
    data = json.loads(result.stdout)
    return data.get("slug") == "accommodation-supplement" and data.get("title") and isinstance(data.get("sections"), list)


results.append(test("benefits get accommodation-supplement returns sections", test_benefit_get))


def test_rate_table_fixture():
    import importlib.util

    spec = importlib.util.spec_from_file_location("winz_rates_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    section = module.parse_rate_section(
        "Synthetic Support",
        """
        <h3>Weekly payment</h3>
        <table><tr><th>Situation</th><th>Net weekly rate</th></tr><tr><td>Single</td><td>$420.00</td></tr></table>
        <p>Rates apply from 1 April 2026.</p>
        """,
    )
    assert section["slug"] == "synthetic-support"
    assert section["tables"][0]["context"] == "Weekly payment"
    assert section["tables"][0]["rows"] == [{"Situation": "Single", "Net weekly rate": "$420.00"}]

    # Empty first <th> heading (e.g. WINZ Home Help table) must preserve column headers.
    empty_head = module.parse_rate_section(
        "Home Help",
        """
        <table>
          <tr><th></th><th>Rate per hour, before tax</th></tr>
          <tr><td>Excluding holiday pay</td><td>$25.21</td></tr>
          <tr><td>Including holiday pay (8%)</td><td>$27.23</td></tr>
        </table>
        """,
    )
    assert empty_head["tables"][0]["headers"] == ["column_1", "Rate per hour, before tax"], empty_head["tables"][0]
    assert empty_head["tables"][0]["rows"][0] == {
        "column_1": "Excluding holiday pay",
        "Rate per hour, before tax": "$25.21",
    }, empty_head["tables"][0]["rows"]

    # Parent flags placed before subcommand must not be clobbered by subparser defaults.
    parser = module.build_parser()
    parsed_year = parser.parse_args(["rates", "--year", "2025", "get", "home-help"])
    assert parsed_year.year == 2025, parsed_year
    parsed_json = parser.parse_args(["rates", "--json", "get", "home-help"])
    assert parsed_json.json is True, parsed_json
    parsed_ben = parser.parse_args(["benefits", "--json", "list"])
    assert parsed_ben.json is True, parsed_ben

    # Path-traversal benefit slugs must fail closed before network access.
    bad_slug = run(["benefits", "get", "../other/page", "--json"])
    assert bad_slug.returncode == 2, (bad_slug.returncode, bad_slug.stderr)

    # Empty/changed A-Z benefit list HTML must fail closed rather than returning [].
    try:
        module.parse_benefit_list("<main><h1>Changed</h1></main>", "https://example.test/benefits", 200, 1)
    except SystemExit as exc:
        assert exc.code == 6, exc.code
    else:
        raise AssertionError("changed benefit-list markup must fail closed")

    print("[PASS] fixture WINZ rate-table, empty-header, CLI flag, slug, and fail-closed parsers")
    return True


results.append(test("fixture rate table parser", test_rate_table_fixture))


def load_cli_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location("winz_rates_current_markup", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_current_rates_page_fixture():
    module = load_cli_module()
    fixture = (SKILL_DIR / "tests" / "fixtures" / "current-rates-page.html").read_text()
    data = module.parse_rates_page(fixture, 2026, "https://example.test/rates", 200, 1)
    by_slug = {payment["slug"]: payment for payment in data["payments"]}
    assert "jobseeker-support" in by_slug
    assert by_slug["jobseeker-support"]["tables"][0]["rows"] == [
        {"Category": "Single, 25 years or over", "Weekly rate after tax": "$372.55"}
    ]
    assert by_slug["funeral-grant"]["tables"] == []
    assert "income and asset tested" in " ".join(by_slug["funeral-grant"]["notes"])
    print("[PASS] fixture current flat WINZ rates-page parser")
    return True


results.append(test("fixture current flat rates-page parser", test_current_rates_page_fixture))


def test_current_benefit_list_fixture():
    module = load_cli_module()
    fixture = (SKILL_DIR / "tests" / "fixtures" / "current-benefit-list.html").read_text()
    data = module.parse_benefit_list(fixture, "https://example.test/benefits", 200, 1)
    assert [benefit["slug"] for benefit in data["benefits"]] == [
        "accommodation-supplement",
        "jobseeker-support",
    ]
    assert data["benefits"][0]["summary"] == "A weekly payment towards accommodation costs."
    print("[PASS] fixture current WINZ benefit-card parser")
    return True


results.append(test("fixture current benefit-card parser", test_current_benefit_list_fixture))


def test_default_rate_year_nz_boundary():
    from datetime import date as real_date, datetime as real_datetime, timezone

    module = load_cli_module()
    utc_instant = real_datetime(2026, 3, 31, 12, 0, 0, tzinfo=timezone.utc)  # 2026-04-01 01:00 NZDT

    class FakeDate(real_date):
        @classmethod
        def today(cls):
            return utc_instant.date()

    class FakeDateTime(real_datetime):
        @classmethod
        def now(cls, tz=None):
            return utc_instant.astimezone(tz) if tz is not None else utc_instant.replace(tzinfo=None)

    orig_date = getattr(module, "date", None)
    orig_datetime = getattr(module, "datetime", None)
    try:
        if orig_date is not None:
            module.date = FakeDate
        if orig_datetime is not None:
            module.datetime = FakeDateTime
        assert module.default_rate_year() == 2026, module.default_rate_year()
        assert module.build_parser().parse_args(["rates"]).year == 2026
    finally:
        if orig_date is not None:
            module.date = orig_date
        if orig_datetime is not None:
            module.datetime = orig_datetime

    # Direct boundary checks around NZ 1 April midnight (2026-03-31 11:00Z == 2026-04-01 00:00 NZDT).
    assert module.default_rate_year(real_datetime(2026, 3, 31, 10, 59, 59, tzinfo=timezone.utc)) == 2025
    assert module.default_rate_year(real_datetime(2026, 3, 31, 11, 0, 0, tzinfo=timezone.utc)) == 2026
    assert module.default_rate_year(real_datetime(2026, 3, 31, 12, 0, 0, tzinfo=timezone.utc)) == 2026
    print("[PASS] fixture NZ Pacific/Auckland 1 April rate-year rollover")
    return True


results.append(test("fixture NZ Pacific/Auckland 1 April rate-year rollover", test_default_rate_year_nz_boundary))

failures = [r for r in results if r is False]
if failures:
    print(f"{len(failures)} test(s) failed.")
    sys.exit(1)
print("All non-skipped tests passed.")
sys.exit(0)
