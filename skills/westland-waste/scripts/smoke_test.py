#!/usr/bin/env python3
"""Check regular hours and the current waste fee period."""
from datetime import datetime
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
SAMPLE = (ROOT / "hours.html").read_text()
PRICES = (ROOT / "fees.html").read_text()
NOW = datetime(2026, 6, 30)


def check_fixture():
    rows, info = cli.hours(SAMPLE, "Franz")
    assert len(rows) == 1 and len(rows[0]["hours"]) == 7 and info["total"] == 8
    assert "Summer" in rows[0]["hours"][3] and "fixture tyres" in rows[0]["group_notes"]
    fees, meta = cli.fees(PRICES, NOW.date())
    assert len(fees) == 25 and fees[6]["section"] == "Non Weighbridge Sites"
    assert fees[-1]["charge"] == "$25.10" and "glass" in meta["trailer_note"]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture fees and hours")
    for mode in ("hours", "fees"):
        try:
            data = cli.lookup(mode)
        except cli.nzfetch.FetchError as exc:
            print("[SKIP] network error:", exc)
            break
        assert data["meta"]["total"] == len(data["results"]) > 0 and data["meta"]["paging_complete"]
        print("[PASS] live", mode, len(data["results"]), data["meta"].get("latest_data", "undated"))
