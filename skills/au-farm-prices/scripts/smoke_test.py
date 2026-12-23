#!/usr/bin/env python3
"""Check all four group parsers and one live price table."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "prices.html"
TODAY = date(2026, 12, 23)
COUNTS = dict.fromkeys(cli.GROUPS.values(), 1)


def check_fixture():
    with patch.object(cli, "MINIMUM", COUNTS):
        issue, rows = cli.parse(SAMPLE.read_text(encoding="utf-8"), TODAY)
    assert issue == "2026-12-17"
    assert [r["group"] for r in rows] == ["world", "grain", "livestock", "dairy"]
    assert rows[0]["latest_price"] == 1250 and rows[0]["unit"] == "Ac/kg clean"
    assert rows[1]["latest_price"] == 390.5 and rows[1]["weekly_change_percent"] == -2
    assert rows[2]["price_12_months_ago"] == 888 and rows[2]["annual_change_percent"] == 15
    assert rows[3]["previous_week"] == 1000 and not rows[3]["stale"]


def main():
    check_fixture()
    print("[PASS] fixture: all groups, units, prices and changes")
    try:
        data = cli.lookup()
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
        return 0
    except ValueError as exc:
        print(f"[FAIL] schema error: {exc}")
        return 1
    assert len(data["results"]) == data["meta"]["total_indicators"] >= 22
    assert any("Cattle Indicator" in r["indicator"] for r in data["results"])
    print(f"[PASS] live: {len(data['results'])} indicators for {data['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
