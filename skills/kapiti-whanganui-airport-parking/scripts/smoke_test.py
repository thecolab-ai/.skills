#!/usr/bin/env python3
"""Verify airport rate."""
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()
KAPITI = (Path(__file__).resolve().parents[1] / "tests/fixtures/kapiti.html").read_text()


def check_fixture():
    short, long, drop = cli.parse(SAMPLE, "whanganui")["results"]
    assert short["free_limit_minutes"] == 40 and drop["limit_minutes"] == 3
    assert long["per_24h_or_part_nzd"] == "18" and long["regular_user_annual_nzd"] == "500"
    short, long = cli.parse(KAPITI, "kapiti")["results"]
    assert short["maximum_per_24h_nzd"] == "10" and long["flat_per_24h_nzd"] == "9.50"
    assert long["typical_hours"]["Saturday"] == "7:00am - 12:00pm"
if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture Airport rates fixtures")
    run = subprocess.run([sys.executable, cli.__file__, "kapiti", "--json"],
                         capture_output=True, text=True, timeout=40)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["total"] == len(data["results"]) == 2
        print("[PASS] live Airport rates", data["meta"]["total"])
