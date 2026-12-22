#!/usr/bin/env python3
"""Smoke tests for comcom-connectivity-map."""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"


def load_cli():
    spec = importlib.util.spec_from_file_location("comcom_connectivity_cli", CLI)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI)] + args,
        capture_output=True,
        text=True,
        cwd=str(SKILL_DIR),
        timeout=60,
    )


def report(status: str, name: str, detail: str = "") -> str:
    print(f"[{status}] {name}")
    if detail:
        print(f"  {detail}")
    return status


def is_network_or_blocked(result: subprocess.CompletedProcess[str]) -> bool:
    text = (result.stderr + "\n" + result.stdout).lower()
    return any(
        marker in text
        for marker in (
            "network error",
            "timeout",
            "timed out",
            "http 403",
            "http 429",
            "http 500",
            "http 502",
            "http 503",
            "http 504",
            "blocked",
            "bot",
            "incapsula",
            "urlopen error",
        )
    )


def json_command(
    name: str,
    args: list[str],
    check,
    *,
    skip_error_statuses: set[str] | None = None,
) -> tuple[str, dict | None]:
    result = run(args)
    if result.returncode != 0:
        if is_network_or_blocked(result):
            return report("SKIP", name, result.stderr[:240] or result.stdout[:240]), None
        if skip_error_statuses and result.returncode in {4, 5}:
            try:
                err_data = json.loads(result.stderr)
            except json.JSONDecodeError:
                err_data = {}
            if isinstance(err_data, dict) and err_data.get("status") in skip_error_statuses:
                return report("SKIP", name, result.stderr[:240] or result.stdout[:240]), None
        return report("FAIL", name, result.stderr[:240] or result.stdout[:240]), None
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        return report("FAIL", name, str(exc)), None
    ok, detail = check(data)
    return report("PASS" if ok else "FAIL", name, detail), data


results: list[str] = []


def test_fixture_parsing() -> str:
    cli = load_cli()
    html = """
    <html><body>
      <iframe src="https://comcom.emtel.co.nz/publicWebsite/"></iframe>
      <ul>
        <li>all the data is as at 30 June 2025.</li>
        <li>at least 50% of the parcel falls within the coverage area.</li>
      </ul>
      <a href="/assets/Provider-List-Updated-26-August-2025.xlsx">
        <span class="file__title">Provider List - Updated 26 August 2025</span>
        <span class="file__description">( 10 KB, XLSX )</span>
      </a>
      <a href="https://example.test/coverage/LayerServer">Rural broadband FeatureServer</a>
      <a href="/assets/2025-Telecommunications-Monitoring-Report-29-June-2026.pdf">
        2025 Telecommunications Monitoring Report - 29 June 2026
      </a>
    </body></html>
    """
    metadata = cli.parse_connectivity_page(html, cli.CONNECTIVITY_URL)
    ok = (
        metadata["map"]["embed_url"] == "https://comcom.emtel.co.nz/publicWebsite/"
        and metadata["coverage_date"] == "2025-06-30"
        and cli.date_from_text("Provider-List-Updated-26-August-2025.xlsx") == "2025-08-26"
        and metadata["provider_list"]["format"] == "xlsx"
        and metadata["methodology"]["parcel_threshold"] == "50%"
        and metadata["layers"][0]["url"] == "https://example.test/coverage/LayerServer"
    )
    if not ok:
        return report("FAIL", "fixture parser extracts map metadata", json.dumps(metadata, indent=2)[:400])

    annual = cli.parse_annual_reports(html, cli.ANNUAL_REPORT_URL)
    ok = annual and annual[0]["year"] == 2025 and annual[0]["format"] == "pdf"
    return report("PASS" if ok else "FAIL", "fixture parser extracts annual report years", json.dumps(annual, indent=2)[:400])


def test_help() -> str:
    result = run(["--help"])
    if result.returncode == 0 and "connectivity" in result.stdout.lower():
        return report("PASS", "--help exits 0")
    return report("FAIL", "--help exits 0", result.stderr[:240] or result.stdout[:240])


results.append(test_fixture_parsing())
results.append(test_help())

years_status, years_data = json_command(
    "list-years returns annual report years",
    ["list-years", "--json"],
    lambda data: (
        data.get("status") == "ok"
        and isinstance(data.get("years"), list)
        and any(isinstance(item.get("year"), int) for item in data["years"]),
        "expected at least one annual report year",
    ),
)
results.append(years_status)

discovered_years = [
    item["year"]
    for item in (years_data or {}).get("years", [])
    if isinstance(item, dict) and isinstance(item.get("year"), int)
]
report_year = max(discovered_years) if discovered_years else dt.date.today().year

summary_status, summary_data = json_command(
    "coverage-summary returns source method and map caveats",
    ["coverage-summary", "--year", str(report_year), "--json"],
    lambda data: (
        data.get("status") == "ok"
        and data.get("fetch_method") == "direct_http"
        and bool(data.get("coverage_date"))
        and isinstance(data.get("map_data_year"), int)
        and data.get("current_map_only") is True
        and data.get("year_supported_for_map") is (data.get("map_data_year") == report_year)
        and bool(data.get("map", {}).get("embed_url")),
        "expected direct_http, map year context, and map embed URL",
    ),
)
results.append(summary_status)

discovered_map_year = (summary_data or {}).get("map_data_year")
map_year = discovered_map_year if isinstance(discovered_map_year, int) else report_year

providers_status, _ = json_command(
    "providers returns named providers and says which source they came from",
    ["providers", "--year", str(map_year), "--json"],
    lambda data: (
        (
            data.get("status") == "ok"
            or (data.get("status") == "partial" and data.get("provider_source") == "questionnaire_respondents")
        )
        and data.get("provider_list", {}).get("url", "").endswith(".xlsx")
        and isinstance(data.get("count"), int)
        and data["count"] > 0,
        "expected non-empty provider rows from the list or the questionnaire",
    ),
    skip_error_statuses={"blocked_by_upstream", "network_error", "network_timeout"},
)
results.append(providers_status)

unsupported_status, _ = json_command(
    "providers flags unsupported map years",
    ["providers", "--year", "1900", "--json"],
    lambda data: (
        data.get("status") == "year_not_available"
        and isinstance(data.get("map_data_year"), int)
        and data.get("map_data_year") != 1900
        and (discovered_map_year is None or data.get("map_data_year") == discovered_map_year)
        and data.get("year_supported_for_map") is False,
        "expected year_not_available for non-current map year",
    ),
)
results.append(unsupported_status)

layers_status, _ = json_command(
    "layer-metadata reports discovered or not_discovered",
    ["layer-metadata", "--year", str(map_year), "--json"],
    lambda data: (
        data.get("status") in {"ok", "not_discovered"}
        and data.get("fetch_method") == "direct_http"
        and isinstance(data.get("layers"), list),
        "expected direct_http layer metadata payload",
    ),
)
results.append(layers_status)

series_status, _ = json_command(
    "series returns fibre, copper and satellite counts",
    ["series", "--json"],
    lambda data: (
        data.get("status") == "ok"
        # A gap in an earlier year is the source's own; it must be named, and the latest year must be there.
        and data.get("complete") is (not data.get("warnings"))
        and all(isinstance(item["values"][-1]["value"], int) for item in data.get("series", [{"values": [{"value": None}]}])),
        "expected a number for the latest year of every headline series",
    ),
)
results.append(series_status)

failures = results.count("FAIL")
skips = results.count("SKIP")
if failures:
    print(f"{failures} test(s) failed; {skips} skipped.")
    sys.exit(1)

print(f"All non-skipped tests passed; {skips} skipped.")
sys.exit(0)
