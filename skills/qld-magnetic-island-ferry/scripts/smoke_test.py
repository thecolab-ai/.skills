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
    regular = cli.parse(page, "standard")
    events = cli.parse(page, "special")
    assert len(regular) == 17 and len(events) == 8
    assert regular[0]["days_or_event"].endswith("*") and regular[10]["from_townsville"] == "3.53pm"
    assert events[-1]["from_magnetic_island"] == "1:03am*"
    return page


def main():
    fixture()
    print("[PASS] fixture markers and departure columns")
    run = subprocess.run([sys.executable, cli.__file__, "standard", "--json"],
                         timeout=25, text=True, capture_output=True)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if run.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"]) == 17
    assert all(r["from_townsville"] and r["from_magnetic_island"] for r in data["results"])
    print("[PASS] live timetable", len(data["results"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
