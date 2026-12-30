#!/usr/bin/env python3
"""Check reduced reports and live daily totals."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
YTD = (ROOT / "daily.html").read_text(encoding="utf-8")
HOLIDAY = (ROOT / "holiday.html").read_text(encoding="utf-8")


def fixtures():
    date, rows, info = cli.daily(YTD, "month", "Auckland")
    assert date.isoformat() == "2026-12-24T01:02:00+13:00"
    assert len(rows) == 2 and info["totals"] == {"2025": 7, "2026": 4}
    date, rows, info = cli.holidays(HOLIDAY)
    assert rows[0]["marked_period_to_date"] == ["2026/2027"] and rows[0]["deaths"]["2026/2027"] == 0
    assert rows[3]["deaths"]["2025"] == 3 and not rows[3]["marked_period_to_date"]


def main():
    fixtures()
    print("[PASS] fixture region totals and in-progress holiday")
    for args in (["ytd"], ["holidays"]):
        data = cli.read(args)
        if "error" in data:
            if data["error"]["code"] in (4, 5):
                print("[SKIP]", data["error"]["message"])
                continue
            print("[FAIL]", data["error"]["message"])
            return 1
        assert data["meta"]["total"] == len(data["results"]) > 0
        print("[PASS] live", args[0], data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
