#!/usr/bin/env python3
"""Exercise the directory and an experience page."""
from datetime import datetime
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / "tests/fixtures/index.xml").read_text(encoding="utf-8")
TOUR = (ROOT / "tests/fixtures/tour.html").read_text(encoding="utf-8")
NOW = datetime.fromisoformat("2026-12-23T12:00:00+00:00")


def fixtures():
    tours, skipped = cli.directory(INDEX, NOW)
    assert not skipped and len(tours) == 2
    row = cli.detail(TOUR, tours[1], NOW)
    assert "$2,500" in row["prices_nzd_incl_gst"] and "4 people" in row["minimum_numbers"]
    assert row["price_valid_to"] == "2027-09-30" and "11:50am" in row["times_and_check_in"]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixtures")
    result = cli.lookup(["flying-fox-heli-hike"])
    if "error" in result:
        if result["error"]["code"] in (4, 5):
            print("[SKIP]", result["error"]["message"])
            raise SystemExit(0)
        raise SystemExit(result["error"]["message"])
    assert result["meta"]["total"] > 0 and result["results"][0]["price_valid_to"]
    print("[PASS]", result["meta"]["total"], "tours and Flying Fox detail")
