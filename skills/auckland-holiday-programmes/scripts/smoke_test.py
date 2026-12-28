#!/usr/bin/env python3
"""Check the trimmed directory and panel before one live directory request."""
from datetime import date
import json
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
INDEX = SAMPLE["index"]
PANEL = "".join(SAMPLE["panel"])
TODAY = date(2026, 12, 23)


def fixtures():
    centres = cli.centres(INDEX)
    assert len(centres) == 2 and centres[0]["address"] == "12 Bute Road, Browns Bay"
    assert cli.fold(centres[1]["centre"]).startswith("otara ")
    result = cli.programme(PANEL, centres[0], TODAY)
    assert result["start"] == "2026-12-21" and result["end"] == "2027-01-29"
    assert result["ages_years"] == "5 to 13" and "8am-5pm" in result["hours"]
    assert result["schedule_url"].endswith("east-coast-bays-summer-holiday-programme-2026-2027.pdf")
    assert result["enrolment_channel"] == "in person only"


def main():
    fixtures()
    print("[PASS] fixture directory, dates, age, hours and schedule")
    result = cli.lookup(["--json"])
    if "error" in result:
        skip = result["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", result["error"]["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert len(rows) == result["meta"]["directory_count"] > 0
    assert all(r["address"] and r["url"].endswith("#programmes") for r in rows)
    print("[PASS] live directory", len(rows), "centres")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
