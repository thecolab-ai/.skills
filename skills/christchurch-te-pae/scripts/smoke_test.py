#!/usr/bin/env python3
"""Check calendar filters, date spans and the live listing."""
from datetime import datetime
import json
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
SITE = (ROOT / "filters.html").read_text()
SAMPLE = json.loads((ROOT / "source-sample.json").read_text())
NOW = datetime(2024, 12, 24)


def check_fixture():
    assert cli.category_id(SITE, "public") == "event-type-3"
    row = cli.event(SAMPLE["data"][0], NOW.date())
    assert row["span_timing"] == "today in span" and row["end_date"] == "2025-01-31"
    assert row["title"] == "Test & Sample"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: names, dates, venue filters")
    try:
        data = cli.lookup()
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        assert data["meta"]["total"] == len(data["results"]) + data["meta"]["skipped_count"]
        assert data["meta"]["paging_complete"]
        assert data["results"] or "None listed" in data["meta"]["warning"]
        assert all(r["event_url"].startswith("https://") for r in data["results"])
        print("[PASS] live", len(data["results"]), "events across", data["meta"]["pages_with_events"], "pages")
