#!/usr/bin/env python3
"""Check APVMA annual tables and the live recall index."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "index.html"
TODAY = date(2026, 12, 23)


def check_fixture():
    stamp, years, rows = cli.parse(SAMPLE.read_text(), TODAY)
    assert stamp == "2026-12-17" and years == [2026, 2025] and len(rows) == 3
    assert rows[0]["label_number"] == "01" and rows[0]["batch_text"] == "000010, 000020"
    assert rows[1]["published"] is None and rows[1]["product"] == "Example*"
    assert rows[2]["registration_or_permit"] == "N/A"


def main():
    check_fixture()
    print("[PASS] fixture: years, leading zeroes and malformed date")
    try:
        data = cli.lookup()
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
        return 0
    assert data["results"] and len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["total"]
    assert all(r["batch_text"] and r["notice_url"].startswith("https://www.apvma.gov.au/") for r in data["results"])
    print(f"[PASS] live: {data['meta']['total']} notices, reviewed {data['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
