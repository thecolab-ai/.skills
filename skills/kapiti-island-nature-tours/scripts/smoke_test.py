#!/usr/bin/env python3
"""Verify island package."""
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()
FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
GUIDED = (FIXTURES / "guided.html").read_text()
NIGHT = (FIXTURES / "overnight.html").read_text()


def check_fixture():
    data = cli.parse(SAMPLE, "day")
    assert data["meta"]["latest_data"] is None and data["meta"]["currency"] is None
    assert data["results"][0]["hours_on_island"] == 5.5
    assert data["results"][1]["from_per_child"] == "$79"
    guided = cli.parse(GUIDED, "guided")
    assert "8:45am" in guided["results"][0]["ferry"]
    assert guided["results"][1]["from_price"] == "$545" and guided["results"][1]["basis"] is None
    stay = cli.parse(NIGHT, "overnight")["results"]
    assert stay[0]["from_per_couple"] == "$1,249.00"
    assert stay[2]["minimum"] == "2 people"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] Island rates fixtures")
    run = subprocess.run([sys.executable, cli.__file__, "day", "--json"],
                         capture_output=True, text=True, timeout=40)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["total"] == len(data["results"]) == 2
        print("[PASS] Island rates", data["meta"]["total"])
