#!/usr/bin/env python3
"""Check dates and links on Dunedin road notices."""
from datetime import datetime
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
INDEX = (ROOT / "index.html").read_text()
NOTICE = (ROOT / "notice.html").read_text()
NOW = datetime(2024, 12, 24, 6, 30)


def check_fixture():
    (a, b), stamp = cli.listing(INDEX, NOW)
    assert a["window_timing"] == "within window" and b["window_timing"] == "future"
    assert stamp.hour == 15 and b["end_local"] == "2025-01-01T15:00"
    assert cli.details(NOTICE, a, NOW.date())["notice_lines"][-1] == "Intermittent access & diversions."


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: time windows, links and notice text")
    try:
        data = cli.lookup()
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        assert data["meta"]["total"] == len(data["results"]) + data["meta"]["skipped_count"] and data["meta"]["paging_complete"]
        assert all(r["url"].startswith(cli.URL + "/") for r in data["results"])
        print("[PASS] live", len(data["results"]), "notices, index updated", data["meta"]["latest_data"])
