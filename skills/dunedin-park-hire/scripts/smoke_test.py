#!/usr/bin/env python3
"""Verify example fee rows and fetch each schedule."""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import cli

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 23, tzinfo=ZoneInfo(cli.ZONE))
PAGES = {key: (ROOT / "tests/fixtures" / (key + ".html")).read_text(encoding="utf-8") for key in cli.TABLES}


def fixtures():
    rows, meta = cli.parse(PAGES["facilities"], "facilities", NOW)
    assert not meta["partial"] and meta["fee_period"] == "2026/27" and meta["gst_inclusive"]
    assert meta["latest_data"] == "2026-06-25T08:51:00+12:00"
    assert "$500" in rows[-1]["item"]
    assert rows[0]["section"] == "Chingford Stables" and rows[0]["price"] == "$31.60"
    rows, meta = cli.parse(PAGES["sportsgrounds"], "sportsgrounds", NOW)
    assert not meta["partial"] and "Tournament" in rows[-1]["item"]
    assert rows[0]["price"] == "Free" and rows[-2]["price"] == "$31.50"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixtures")
    for mode in PAGES:
        result = cli.lookup([mode])
        if "error" in result:
            if result["error"]["code"] in (4, 5):
                print("[SKIP]", result["error"]["message"])
                break
            raise SystemExit(result["error"]["message"])
        assert len(result["results"]) == result["meta"]["total"] > 0 and not result["meta"]["partial"]
        print("[PASS]", mode, result["meta"]["total"])
