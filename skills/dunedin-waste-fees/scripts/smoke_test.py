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
    assert meta["latest_data"] == "2026-06-25T08:55:00+12:00" and len(rows) == 14
    assert "includes ETS" in rows[0]["section"] and rows[0]["price"] == "$17.00"
    assert "excludes ETS" in rows[1]["section"] and rows[1]["price"] == "$5.50"
    assert rows[-3]["price"] == "As per recovery costs" and "e-Waste" in rows[-3]["section"]
    assert rows[-1]["price"] == "$482.00"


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
    print("[PASS] live waste fees", data["meta"]["fee_period"], data["meta"]["total"])
