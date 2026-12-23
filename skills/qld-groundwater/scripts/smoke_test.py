#!/usr/bin/env python3
"""Check layout fixtures and a live Queensland monitoring bore."""
from datetime import date
from pathlib import Path

import cli

SAMPLES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
TODAY = date(2026, 12, 23)
BOX = (151.6, -27.8, 151.9, -27.3)


def check_fixture():
    count, rows = cli.read_levels((SAMPLES / "levels.csv").read_text(), "123", TODAY)
    assert count == 4 and [r["pipe"] for r in rows] == ["A", "A", "B"]
    assert rows[0]["measurement_m"] == -5 and not rows[0]["over_180_days_old"]
    assert rows[1]["time_hhmm"] is None and rows[1]["measurement_m"] is None
    assert rows[2]["has_remark"] and rows[2]["over_180_days_old"]


def main():
    check_fixture()
    print("[PASS] fixture: pipe dates, ties, missing values, age")
    try:
        page = cli.find(BOX, 1, False)
        data = cli.levels("42230934")
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
        return 0
    assert page["meta"]["total"] >= len(page["results"]) > 0
    assert data["results"] and all(r["rn"] == "42230934" for r in data["results"])
    print(f"[PASS] live: {page['meta']['total']} bores, latest report date {data['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
