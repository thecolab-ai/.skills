#!/usr/bin/env python3
"""Check both trimmed standard tables then one public timetable page."""
from datetime import date
import json
from pathlib import Path
import subprocess
import sys

import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(path.read_text(encoding="utf-8"))["html"]
    tables, stamp, lead, duration = cli.parse(page, date(2026, 12, 23))
    assert stamp == "2025-03-12" and (lead, duration) == (40, 50)
    assert len(tables["cape-jervis"]) == len(tables["penneshaw"]) == 11
    assert tables["cape-jervis"][2]["coach_marked"] and tables["penneshaw"][1]["coach_marked"]
    return page


def main():
    fixture()
    print("[PASS] fixture check-in, duration and coach marks")
    run = subprocess.run([sys.executable, cli.__file__, "cape-jervis", "--json"],
                         timeout=25, text=True, capture_output=True)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if run.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"]) == 11
    assert all(r["origin"] == "Cape Jervis" for r in data["results"])
    print("[PASS] live timetable", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
