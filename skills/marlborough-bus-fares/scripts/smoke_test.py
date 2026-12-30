#!/usr/bin/env python3
"""Verify bus fares."""
import json
from pathlib import Path
import subprocess
import sys

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()
LOCAL = (Path(__file__).resolve().parents[1] / "tests/fixtures/local.html").read_text()
ABOUT = ("<h1>About Our Bus Services</h1>cash only service<h2>Fares</h2>"
         "SuperGold restrictions<h2>Public Holidays</h2>Closed<h2>Bikes on buses</h2>Details</html>")


def check_fixture():
    data = cli.parse(SAMPLE, "3", ABOUT)
    assert data["meta"]["total"] == 3 and data["meta"]["latest_data"] is None
    assert data["results"][0]["adult_nzd"] == 6 and data["results"][-1]["concession_nzd"] == 1.7
    assert "SuperGold restrictions" in data["meta"]["general_conditions"]
    local = cli.parse(LOCAL, "1", ABOUT)
    assert local["results"][0]["adult_nzd"] == 3.5
    assert local["results"][0]["concession_nzd"] == 1.4
    assert local["meta"]["operating_notes"] is None


if __name__ == "__main__":
    check_fixture()
    print("[PASS] Marlborough bus fixtures")
    run = subprocess.run([sys.executable, cli.__file__, "1", "--json"],
                         capture_output=True, text=True, timeout=40)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
    elif run.returncode:
        print(f"[FAIL] {data['error']['message']}")
        raise SystemExit(run.returncode)
    else:
        assert data["meta"]["total"] == len(data["results"]) == 1
        print("[PASS] Marlborough bus", data["meta"]["latest_data"])
