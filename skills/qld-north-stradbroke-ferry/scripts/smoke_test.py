#!/usr/bin/env python3
"""Check weekly and event departures then one public timetable page."""
import json
from pathlib import Path
import subprocess
import sys

import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(path.read_text(encoding="utf-8"))["html"]
    vehicles, special = cli.parse(page, "vehicle")
    foot, _ = cli.parse(page, "passenger")
    assert special and len(vehicles) == 20 and len(foot) == 52
    assert vehicles[0]["vessel"] == "Minjerribah" and vehicles[3]["vessel"] == "Sea Breeze"
    assert foot[14]["time_aest"] == "12:03" and foot[-1]["time_aest"] == "16:37"
    return page


def main():
    fixture()
    print("[PASS] fixture markers and departure columns")
    run = subprocess.run([sys.executable, cli.__file__, "passenger", "--json"],
                         timeout=25, text=True, capture_output=True)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if run.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert len(data["results"]) in (28, 52)
    print("[PASS] live passenger departures", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
