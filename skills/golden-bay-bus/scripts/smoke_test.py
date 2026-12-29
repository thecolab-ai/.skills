#!/usr/bin/env python3
"""Test scheduled stops, fares and FAQ scope."""
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys

from unittest.mock import patch
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()
FIX = Path(__file__).resolve().parents[1] / "tests/fixtures"
FARES = (FIX / "fares.html").read_text()
FAQ = (FIX / "faq.html").read_text().replace("MORE", "".join(
    f"<tr><td>Test {i}</td><td>Sample</td><td>Address</td></tr>" for i in range(5)))


@patch.object(cli, "STANDARD", ["Riwaka", "Wainui"])
@patch.object(cli, "LOCAL", ["Pohara", "Wainui"])
@patch.object(cli, "ROUTES", {("Tākaka", "Wainui"): 2})
def check_fixture():
    now = datetime(2026, 12, 24, tzinfo=cli.nztime.NZ)
    with patch.object(cli, "fetch", side_effect=[SAMPLE, FAQ, FARES, FAQ]):
        times, prices = cli.lookup("timetable", now), cli.lookup("fares", now)
    assert times["results"][-1]["time"] == "2:55pm"
    assert times["results"][-1]["stop"] == "Wainui**"
    assert "Christmas" in times["meta"]["faq_christmas"]
    assert prices["results"][0]["price_nzd"] == 60 and "$62" in prices["meta"]["faq_wainui"]
    assert prices["meta"]["children"][0]["price"] == "Free"
    assert prices["meta"]["total"] == 4 and prices["meta"]["paging_complete"]
if __name__ == "__main__":
    check_fixture()
    print("[PASS] stops, fare groups and FAQ")
    run = subprocess.run([sys.executable, cli.__file__, "timetable", "--json"],
                         capture_output=True, text=True, timeout=40)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["total"] == len(data["results"]) == 22
        print("[PASS] Go Bus timetable", data["meta"]["latest_data"])
