#!/usr/bin/env python3
"""Smoke tests for doc-nz.

Deterministic CLI and HTML/JSON fixture assertions always fail closed.
Live DOC checks skip cleanly (`[SKIP] live ...`) on upstream block/outage
exit codes (4/5) or transient network errors.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"
FIXTURES = SKILL_DIR / "tests" / "fixtures"

OUTAGE_EXIT_CODES = {4, 5}
TRANSIENT_MARKERS = (
    "network error",
    "upstream unavailable",
    "blocked after",
    "rate-limited",
    "timed out",
    "timeout",
    "http 403",
    "http 406",
    "http 429",
    "http 451",
    "http 500",
    "http 502",
    "http 503",
    "http 504",
)


def run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI)] + args,
        capture_output=True,
        text=True,
        cwd=str(SKILL_DIR),
        timeout=30,
    )


def load_cli():
    spec = importlib.util.spec_from_file_location("doc_nz_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def is_outage_or_block(result: subprocess.CompletedProcess) -> bool:
    if result.returncode in OUTAGE_EXIT_CODES:
        return True
    combined = (result.stderr + "\n" + result.stdout).lower()
    return any(marker in combined for marker in TRANSIENT_MARKERS)


def test_deterministic(kind: str, name: str, fn) -> str:
    try:
        ok = fn()
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {kind} {name}")
        return status
    except Exception as e:
        print(f"[FAIL] {kind} {name}")
        print(f"  error: {e}")
        return "FAIL"


def test_live(name: str, args: list[str], validator) -> str:
    try:
        result = run(args)
    except subprocess.TimeoutExpired as e:
        print(f"[SKIP] live {name} (timed out: {e})")
        return "SKIP"
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip().splitlines()
        snippet = detail[0][:200] if detail else f"exit {result.returncode}"
        if is_outage_or_block(result):
            print(f"[SKIP] live {name} (exit {result.returncode}: {snippet})")
            return "SKIP"
        print(f"[FAIL] live {name}")
        print(f"  exit {result.returncode}: {snippet}")
        return "FAIL"
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as e:
        print(f"[FAIL] live {name}")
        print(f"  invalid JSON: {e}")
        return "FAIL"
    ok, reason = validator(data)
    if ok:
        print(f"[PASS] live {name}")
        return "PASS"
    print(f"[FAIL] live {name}")
    print(f"  {reason}")
    return "FAIL"


results: list[str] = []


def check_help() -> bool:
    result = run(["--help"])
    return result.returncode == 0


results.append(test_deterministic("contract", "--help exits 0", check_help))


def check_great_walk_fixture() -> bool:
    module = load_cli()
    record = module.normalize_great_walk(
        {
            "PlaceId": 42,
            "Name": "Synthetic Track",
            "AllowWebBooking": "true",
            "IsWebViewable": 1,
            "IsAvailableForGreatwalk": True,
            "FixedGWMinNight": "2",
            "FixedGWMaxNight": "4",
            "Description": '<a href="https://www.doc.govt.nz/synthetic-track">DOC page</a>',
        }
    )
    assert record["place_id"] == 42
    assert record["status"] == "open"
    assert record["fixed_min_nights"] == 2
    assert record["doc_url"] == "https://www.doc.govt.nz/synthetic-track"
    assert module.night_bounds({"MinNoofNights": 1, "MaxNoofNights": 0}, {}) == (1, None, False)
    assert module.night_bounds({"MinNoofNights": 2, "MaxNoofNights": 4}, {}) == (2, 4, False)
    return True


results.append(test_deterministic("fixture", "Great Walk parser and night_bounds", check_great_walk_fixture))


def check_html_fixtures() -> bool:
    module = load_cli()
    assert module.attr_value('subtitle="wrong" title="right"', "title") == "right"
    assert module.attr_value('title = "spaced"', "title") == "spaced"

    alerts_index = (FIXTURES / "alerts-index.html").read_text(encoding="utf-8")
    regions = module.parse_alert_regions(alerts_index, module.ALERTS_INDEX)
    assert [r["title"] for r in regions] == ["Fiordland alerts", "Canterbury alerts"]
    assert [r["slug"] for r in regions] == ["fiordland", "canterbury"]

    region_html = (FIXTURES / "region-alerts.html").read_text(encoding="utf-8")
    components = module.parse_alert_components(region_html)
    assert len(components) == 1
    assert components[0]["guid"] == "3f657f9a-e0b8-4c71-a7f8-662c234cf444"
    assert components[0]["title"] == "Fiordland alerts"

    track_html = (FIXTURES / "track-page.html").read_text(encoding="utf-8")
    track_components = module.parse_alert_components(track_html)
    assert len(track_components) == 1
    assert track_components[0]["title"] == "Routeburn alerts"

    error_html = (FIXTURES / "error-page.html").read_text(encoding="utf-8")
    for bad_html in ("", "   ", error_html):
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                module.parse_alert_regions(bad_html, module.ALERTS_INDEX)
            raise AssertionError("expected error/empty HTML to fail closed")
        except SystemExit as exc:
            assert exc.code == 6
    return True


results.append(test_deterministic("fixture", "HTML alert and page parsers", check_html_fixtures))

results.append(
    test_live(
        "great-walks returns great_walks[]",
        ["great-walks", "--json"],
        lambda data: (
            isinstance(data.get("great_walks"), list) and len(data["great_walks"]) >= 1,
            "Expected great_walks[] with at least one result",
        ),
    )
)

results.append(
    test_live(
        "region alerts are read",
        ["alerts", "--region", "coromandel", "--json"],
        lambda data: (isinstance(data.get("total_alerts"), int) and data.get("truncated") is False, "Expected every alert for the region"),
    )
)

results.append(
    test_live(
        "pesticides finds 1080 by its common name",
        ["pesticides", "--pesticide", "1080", "--limit", "1", "--json"],
        lambda data: (len(data.get("results") or []) == 1, "Expected at least one 1080 block nationally"),
    )
)

results.append(
    test_live(
        "alerts returns regions[]",
        ["alerts", "--json"],
        lambda data: (
            isinstance(data.get("regions"), list) and len(data["regions"]) >= 1,
            "Expected regions[] in alerts response",
        ),
    )
)

results.append(
    test_live(
        "huts returns places[]",
        ["huts", "--limit", "3", "--json"],
        lambda data: (
            isinstance(data.get("places"), list),
            "Expected places[] in huts response",
        ),
    )
)

failures = results.count("FAIL")
if failures:
    print(f"{failures} test(s) failed.")
    sys.exit(1)

if "PASS" in results[3:]:
    print("[PASS] live smoke assertions completed")
else:
    print("[SKIP] live checks skipped due to upstream block/outage")
sys.exit(0)
