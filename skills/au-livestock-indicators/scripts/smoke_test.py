#!/usr/bin/env python3
"""Verify trimmed MLA reports offline and one live indicator."""
from datetime import date
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def check_fixture():
    eyci, trade, _ = SAMPLE["indicators"]["data"]
    ham, = [r for r in SAMPLE["yards"]["data"] if r["saleyard_id"] == "HAM"]
    day = date(2026, 12, 16)
    row = cli.price(SAMPLE["yard"]["data"], trade, ham, day, day)
    assert row["indicator_value"] == "1154.8436" and row["head_count"] == 22060
    assert row["state_id"] == "VIC" and row["saleyard_desc"] == "Hamilton"
    row = cli.price(SAMPLE["overall"]["data"], eyci, None, day, date(2026, 12, 22))
    assert row["indicator_units"] == "c/kg cwt" and row["head_count"] == 3162


if __name__ == "__main__":
    check_fixture()
    live = cli.request(["WYCI"])
    if "error" in live and live["error"]["code"] in (4, 5):
        print("[SKIP]", live["error"]["message"])
    elif "error" not in live and not live["results"]:
        assert live["meta"]["total"] == 0 and "No prices listed" in live["meta"]["note"]
        print("[PASS] live report with no prices listed")
    else:
        assert "error" not in live, live.get("error")
        row, = live["results"]
        assert row["indicator_id"] == 1 and row["calendar_date"] == live["meta"]["latest_data"]
        print("[PASS] fixture and live", row["calendar_date"], row["indicator_value"], row["indicator_units"])
