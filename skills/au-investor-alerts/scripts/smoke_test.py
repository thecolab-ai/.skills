#!/usr/bin/env python3
"""Check Moneysmart's alert list format and attribution."""
import json
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/alerts.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = payload["records"]
    today = date(2026, 12, 23)
    hits, latest = cli.search(rows, "aram binary options", today)
    assert hits[0]["matched_fields"] == ["alias"] and hits[0]["updated"] == "Pre 2023"
    assert latest == date(2024, 7, 5)
    hits, _ = cli.search(rows, "alara", today)
    assert hits[0]["category"] == "Imposter" and hits[0]["listed_name"].startswith("Impersonation of")
    return rows


if __name__ == "__main__":
    check_fixtures()
    print("[PASS] fixture legacy dates, aliases and imposter labels")
    data = cli.lookup(["recovery", "--limit", "1"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert data["meta"]["searched"] >= data["meta"]["total"] >= 1
    assert data["meta"]["credit"] and data["meta"]["notice"]
    print("[PASS] live Moneysmart list search and attribution")
