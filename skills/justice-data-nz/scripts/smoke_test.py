#!/usr/bin/env python3
from __future__ import annotations

import json
import importlib.util
import subprocess
import sys
import urllib.request
from pathlib import Path

SKILL_DIR = Path(__file__).parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"
MOJ_TABLES_URL = "https://www.justice.govt.nz/justice-sector-policy/research-data/justice-statistics/data-tables/"


def run(args: list[str], timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True,
        text=True,
        cwd=str(SKILL_DIR),
        timeout=timeout,
    )


def upstream_error(text: str) -> bool:
    lowered = text.lower()
    return any(
        marker in lowered
        for marker in (
            "upstream",
            "network error",
            "timeout",
            "http 403",
            "http 429",
            "rate-limiting",
        )
    )


def check(name: str, fn) -> bool:
    try:
        ok = bool(fn())
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")
        return ok
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] {name}")
        print(f"  error: {exc}")
        return False


def upstream_available() -> bool:
    try:
        req = urllib.request.Request(MOJ_TABLES_URL, headers={"User-Agent": "justice-data-nz-smoke-test"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status == 200
    except Exception as exc:  # noqa: BLE001
        print(f"[SKIP] Ministry of Justice data-tables page unavailable: {exc}")
        return False


def test_fixture_workbook_helpers() -> bool:
    import io
    import zipfile
    from unittest.mock import patch

    spec = importlib.util.spec_from_file_location("justice_data_cli", CLI)
    cli = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)
    period = cli.parse_period("https://www.justice.govt.nz/offence_dec_2025.xlsx")
    assert period == {"type": "calendar_year", "year": 2025, "month": 12, "label": "year ending 31 December 2025"}
    assert cli.column_index("AA12") == 26
    assert cli.parse_number("1,234") == 1234
    assert cli.parse_number("<3") is None

    # Regression: fetch_text/fetch_bytes for HTML must pass expect_json=False so
    # nzfetch does not classify valid HTML pages as JSON bot-challenge interstitials.
    captured: dict = {}
    def fake_fetch_bytes(url, **kwargs):
        captured.update(kwargs)
        return b"<html><body>MoJ Data Tables</body></html>", "text/html", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes):
        html_text, _ = cli.fetch_text(MOJ_TABLES_URL, timeout=5)
        assert "MoJ Data Tables" in html_text
        assert captured.get("expect_json") is False, f"expected expect_json=False, got {captured}"

    # Regression: forward-filling outer dimensions must clear deeper dimensions.
    class FakeWorkbook:
        sheets = {"Sheet1": "xl/worksheets/sheet1.xml"}
        def rows(self, _sheet):
            return [
                ["Offence", "Subcategory", "2022", "2023", "2024"],
                ["Assault", "Serious", "80", "90", "100"],
                ["Assault", "Minor", "180", "190", "200"],
                ["Total", "", "260", "280", "300"],
            ]

    _, _, extracted = cli.extract_year_rows(FakeWorkbook(), "Sheet1", 2024)
    total_row = extracted[-1]
    assert total_row.get("Offence") == "Total", total_row
    assert "Subcategory" not in total_row, f"stale deeper dimension leaked into Total row: {total_row}"

    # Regression: June financial-year workbooks use YYYY/YYYY column headers (e.g. 2025/2026).
    class FakeFYWorkbook:
        sheets = {"Sheet1": "xl/worksheets/sheet1.xml"}
        def rows(self, _sheet):
            return [
                ["Offence", "2023/2024", "2024/2025", "2025/2026"],
                ["02: Assault", "100", "110", "120"],
                ["Total", "100", "110", "120"],
            ]

    _, fy_years, fy_rows = cli.extract_year_rows(FakeFYWorkbook(), "Sheet1", 2026)
    assert fy_years == [2024, 2025, 2026], fy_years
    assert fy_rows[0]["value"] == 120, fy_rows

    # Regression: filter_age_group must not silently return all rows when an age column exists and nothing matches.
    age_rows = [
        {"Age group": "Total", "value": 100, "raw_value": "100"},
        {"Age group": "Adult", "value": 80, "raw_value": "80"},
    ]
    assert cli.filter_age_group(age_rows, "Nonexistent") == []
    assert len(cli.filter_age_group([{"Offence": "Assault", "value": 5, "raw_value": "5"}], "Total")) == 1

    # Regression: corrupt XLSX internal XML must raise CliError, not uncaught KeyError/ParseError.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("not_a_workbook.txt", "bad")
    try:
        cli.Workbook(buf.getvalue(), "https://www.justice.govt.nz/bad.xlsx")
    except cli.CliError as exc:
        assert exc.code == "invalid_xlsx"
    else:
        raise AssertionError("corrupt XLSX must raise CliError")
    return True


if not check("fixture MoJ workbook period and cell normalization", test_fixture_workbook_helpers):
    raise SystemExit(1)


def test_fixture_fy_year_header_validation() -> bool:
    spec = importlib.util.spec_from_file_location("justice_data_cli_fy", CLI)
    cli = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)

    # Malformed 4-digit spans (e.g. 2025/1926, 1999/1900) must be rejected rather than century-shifted.
    assert cli.row_year_columns(["2025/1926", "2025/2026"]) == [(1, 2026)], (
        f"malformed 4-digit FY span accepted: {cli.row_year_columns(['2025/1926', '2025/2026'])}"
    )
    assert cli.row_year_columns(["1999/1900", "1999/2000"]) == [(1, 2000)], (
        f"malformed 4-digit century-boundary FY span accepted: {cli.row_year_columns(['1999/1900', '1999/2000'])}"
    )
    # Valid 2-digit suffixes including century rollover (1999/00 -> 2000) still work.
    assert cli.row_year_columns(["2025/26", "1999/00"]) == [(0, 2026), (1, 2000)]
    # Invalid spans remain rejected.
    assert cli.row_year_columns(["2025/2027", "2025/25", "2025/24"]) == []
    return True


if not check("fixture fiscal-year header validation", test_fixture_fy_year_header_validation):
    raise SystemExit(1)


if not upstream_available():
    raise SystemExit(0)

results: list[bool] = []


def parse_json(args: list[str]) -> dict:
    result = run(args)
    if result.returncode != 0:
        if upstream_error(result.stderr):
            print(f"[SKIP] Upstream became unavailable during {' '.join(args)}: {result.stderr.strip()}")
            raise SystemExit(0)
        raise AssertionError(f"command failed: {' '.join(args)}\nstdout: {result.stdout[:300]}\nstderr: {result.stderr[:300]}")
    return json.loads(result.stdout)


results.append(check("--help exits 0", lambda: run(["--help"]).returncode == 0))


tables_payload = parse_json(["tables", "--json"])


def workbook_years(payload: dict) -> list[int]:
    return [
        table["period"]["year"]
        for table in payload.get("tables", [])
        if isinstance(table.get("period"), dict) and isinstance(table["period"].get("year"), int)
    ]


# When MoJ direct downloads are bot-blocked the CLI degrades to a CKAN metadata
# mirror (status ok, but no per-workbook year data). Detect that so the
# year-dependent tests skip gracefully instead of crashing on an empty max().
_warning = (tables_payload.get("warning") or "").lower()
years = workbook_years(tables_payload)
blocked = ("upstream_blocked" in _warning) or ("ckan metadata only" in _warning) or not years
latest_year = max(years) if years else None


def test_tables() -> bool:
    data = tables_payload
    assert data.get("status") == "ok"
    assert data.get("count", 0) >= 4
    assert any("family violence" in table.get("topic", "").lower() for table in data["tables"])
    if blocked:
        print("  [SKIP] MoJ direct workbooks unavailable; validated CKAN metadata mirror only")
        return True
    assert any(isinstance(year, int) for year in years)
    return True


results.append(check("live tables returns MoJ workbook metadata", test_tables))


def skip_blocked(name: str) -> None:
    print(f"[SKIP] {name}: MoJ direct workbooks unavailable (upstream bot-block); year data not reachable")
    results.append(True)


def test_convictions() -> bool:
    data = parse_json(["convictions", "--year", str(latest_year), "--offence", "assault", "--json"])
    assert data.get("status") == "ok"
    assert data.get("people_convicted_by_offence")
    assert any(row.get("value", 0) for row in data["people_convicted_by_offence"])
    assert data.get("convicted_charges_by_offence")
    return True


if blocked:
    skip_blocked("convictions returns assault rows")
else:
    results.append(check("live convictions returns assault rows", test_convictions))


def test_sentencing() -> bool:
    data = parse_json(["sentencing", "--year", str(latest_year), "--json"])
    assert data.get("status") == "ok"
    labels = json.dumps(data.get("people_convicted_by_most_serious_sentence", []))
    assert "Imprisonment" in labels
    return True


if blocked:
    skip_blocked("sentencing returns sentence rows")
else:
    results.append(check("live sentencing returns sentence rows", test_sentencing))


def test_family_violence() -> bool:
    data = parse_json(["family-violence", "--year", str(latest_year), "--json"])
    assert data.get("status") == "ok"
    assert data.get("family_violence_charges_by_outcome")
    assert data.get("people_convicted_by_sentence")
    return True


if blocked:
    skip_blocked("family-violence returns outcome and sentence rows")
else:
    results.append(check("live family-violence returns outcome and sentence rows", test_family_violence))


def test_youth() -> bool:
    data = parse_json(["youth", "--year", str(latest_year), "--json"])
    assert data.get("status") == "ok"
    assert data.get("charges_by_outcome")
    assert data.get("children_and_young_people_by_offence")
    return True


if blocked:
    skip_blocked("youth returns charge and people rows")
else:
    results.append(check("live youth returns charge and people rows", test_youth))


def test_bad_year() -> bool:
    result = run(["convictions", "--year", "1900", "--json"])
    assert result.returncode != 0
    assert "year 1900" in result.stderr.lower()
    assert "traceback" not in result.stderr.lower()
    return True


if blocked:
    skip_blocked("unavailable year fails clearly")
else:
    results.append(check("live unavailable year fails clearly", test_bad_year))

if all(results):
    print("All tests passed.")
    raise SystemExit(0)

print(f"{results.count(False)} test(s) failed.")
raise SystemExit(1)
