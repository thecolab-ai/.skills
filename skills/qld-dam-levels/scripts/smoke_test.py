#!/usr/bin/env python3
"""Offline source checks followed by one bounded live request."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "levels.html"
NOW = datetime.fromisoformat("2026-12-23T20:30:00+10:00")


def check_fixture():
    with patch.object(cli, "MIN_DAMS", 2):
        stamp, rows = cli.parse(SAMPLE.read_text(encoding="utf-8"), NOW)
    assert stamp == "2026-12-23T19:04:00+10:00"
    assert len(rows) == 2 and rows[0]["dam"] == "Atkinson"
    assert rows[0]["current_ml"] == 18590 and rows[0]["comment"] is None
    assert rows[1]["full_supply_ml"] == 61000 and rows[1]["percent_full"] == 106.2
    assert rows[1]["comment"] == "Dam is spilling"
    assert rows[1]["observed_at"] == "2026-12-23T18:00:00+10:00"


def main():
    check_fixture()
    print("[PASS] fixture: two observations, ML, percent, comments and times")
    try:
        data = cli.lookup(None)
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
        return 0
    except ValueError as exc:
        print(f"[FAIL] schema error: {exc}")
        return 1
    assert len(data["results"]) == data["meta"]["total_dams"] >= 25
    assert any(r["dam"] == "Wivenhoe" for r in data["results"])
    print(f"[PASS] live: {len(data['results'])} dams at {data['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
