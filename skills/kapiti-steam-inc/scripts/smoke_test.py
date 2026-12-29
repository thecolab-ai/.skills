#!/usr/bin/env python3
"""Verify Steam Inc tour cards and live index."""
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()


def check_fixture():
    day = datetime(2026, 12, 24).date()
    data = cli.parse(SAMPLE, "", day)
    one, two, three = data["results"]
    assert one["date_passed"] and one["headline_fares"]["adult"] == "from $99"
    assert one["upcoming_departures"] == "Upcoming departures: 7th February | 4th April 2027"
    assert one["departure"] == "3:20pm Blenheim" and one["details_url"].endswith("/tkrc/")
    assert two["listed_date"] is None and two["date_passed"] is None
    assert "headline_fares" not in three and three["listed_date"] == "2027-04-03"
    assert cli.parse(SAMPLE, "Paekākāriki", day)["results"] == [dict(three, matched_fields=["title"])]
    assert data["meta"]["latest_data"] == "2026-12-15"
    assert data["meta"]["total"] == 3 and data["meta"]["paging_complete"]
if __name__ == "__main__":
    check_fixture()
    print("[PASS] tour dates and fares")
    run = subprocess.run([sys.executable, cli.__file__, "--json"],
                         capture_output=True, text=True, timeout=40)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["total"] == len(data["results"]) > 1
        print("[PASS] Steam index", data["meta"]["latest_data"])
