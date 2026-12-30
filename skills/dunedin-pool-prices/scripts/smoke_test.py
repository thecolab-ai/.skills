#!/usr/bin/env python3
"""Check reduced fee tables and a live council schedule."""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import cli

NOW = datetime(2026, 12, 23, tzinfo=ZoneInfo("Pacific/Auckland"))
PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/fees.html").read_text(encoding="utf-8")


def fixtures():
    rows, meta = cli.parse(PAGE, NOW)
    assert meta["fee_period"] == "2026/27" and meta["gst_inclusive"] and not meta["partial"]
    assert meta["latest_data"] == "2026-06-25T07:33:00+12:00" and len(rows) == 6
    assert rows[0]["price"] == "$9.20" and rows[2]["price"] == "Free"
    assert "26 December" in rows[3]["section"] and rows[3]["price"] == "$150.00"
    assert "31 December" in rows[4]["section"] and rows[4]["price"] == "$85.90"
    assert "1:4 ratio" in rows[-1]["item"] and "travel charge" in meta["notes"][-1]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
            raise SystemExit(0)
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    assert len(data["results"]) == data["meta"]["total"] > 0 and not data["meta"]["partial"]
    print("[PASS] live aquatic fees", data["meta"]["fee_period"], data["meta"]["total"])
