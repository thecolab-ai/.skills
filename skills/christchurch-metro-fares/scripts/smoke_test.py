#!/usr/bin/env python3
"""Check split spans, fare groups and the live fare and cap tables."""
from datetime import datetime
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
SAMPLE = (ROOT / "fares.html").read_text()
NEWS = (ROOT / "change.html").read_text()
NOW = datetime(2026, 2, 20)


def check_fixture():
    rows, info = cli.fares(SAMPLE, NOW.date())
    assert len(rows) == 10 and rows[0]["prices"] == {"Bus": "$1.00", "Ferry": "$6.00"}
    assert rows[-1]["prices"]["Ferry weekly fare cap"] == "$4"
    updates, notes = cli.announced(NEWS, info["notice"], NOW.date())
    assert len(updates) == 5 and notes["announcement_notes"][0].endswith("$3.70")


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture fares, caps and change")
    try:
        page = cli.fetch(cli.URL)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        rows, info = cli.fares(page, datetime.now(cli.ZoneInfo(cli.ZONE)).date())
        assert len(rows) == 10 and info["free_travel"] and info["cap_conditions"]
        print("[PASS] live", len(rows), "fare and cap rows")
