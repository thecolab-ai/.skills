#!/usr/bin/env python3
"""Verify sailing."""
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()


def check_fixture():
    data = cli.parse(SAMPLE, "high", "EXAMPLE")
    north, south = data["results"]
    assert north["sailings"][0]["time_as_listed"] == "9:20 (drop off only)"
    assert south["sailings"][0] == dict(service="12.30 Return to Kaiteretere", time_as_listed="11:30**")
    assert south["one_way_nzd"] == "30.50" and "Example Bay" in data["meta"]["warning"]
    assert data["meta"]["notes"][-1] == "** Restricted."
    assert data["meta"]["total"] == 6 and data["meta"]["paging_complete"]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture Wilsons sailing")
    run = subprocess.run([sys.executable, cli.__file__, "high", "--json"],
                         capture_output=True, text=True, timeout=40)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["total"] == len(data["results"]) >= 4
        print("[PASS] live Wilsons sailing", data["meta"]["latest_data"])
