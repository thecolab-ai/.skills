#!/usr/bin/env python3
"""Check Karratha dates then one public timetable page."""
from datetime import date
import json
from pathlib import Path
import subprocess
import sys

import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(path.read_text(encoding="utf-8"))["html"]
    boards = cli.parse(page, date(2026, 12, 31))
    assert boards["arrivals"][0]["estimated"] == "00:14"
    assert boards["departures"][0]["gate"] is None
    return page


def main():
    fixture()
    print("[PASS] fixture times and unknown gate")
    run = subprocess.run([sys.executable, cli.__file__, "arrivals", "--json"],
                         timeout=25, text=True, capture_output=True)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if run.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert len(data["results"]) > 0
    print("[PASS] live Karratha arrivals", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
