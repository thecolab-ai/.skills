#!/usr/bin/env python3
"""Verify Centrepoint."""
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()
PRICES = (Path(__file__).resolve().parents[1] / "tests/fixtures/prices.html").read_text()


def check_fixture():
    now = datetime(2026, 12, 24, tzinfo=cli.nztime.NZ)
    dates = cli.parse(SAMPLE, "add-ons", now)
    assert dates["results"][0]["start"] == "2027-04-01"
    assert dates["results"][1]["end"] == "2027-10-23"
    assert dates["meta"]["latest_data"] == "2027"
    data = cli.parse(PRICES, "prices", now)
    assert data["meta"]["total"] == 10 and data["meta"]["paging_complete"]
    assert data["results"][0]["nzd"] == 54 and data["results"][5]["early_bird_nzd"] == 54
    assert data["results"][-1]["early_bird_nzd"] is None
    assert "Selected performances" in data["meta"]["warning"]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture Centrepoint fixtures")
    run = subprocess.run([sys.executable, cli.__file__, "season", "--json"],
                         capture_output=True, text=True, timeout=40)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["total"] == len(data["results"]) == 5
        print("[PASS] live Centrepoint", data["meta"]["latest_data"])
