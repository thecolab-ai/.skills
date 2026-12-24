#!/usr/bin/env python3
"""Check seasonal timetables then one public timetable page."""
from datetime import date
import json
from pathlib import Path
import subprocess
import sys

import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(path.read_text(encoding="utf-8"))["html"]
    rows = cli.parse(page, "Manly Wharf 2", "Weekdays", date(2026, 12, 24))
    assert len(rows) == 2 and rows[0]["departures"][0] == "06:11"
    assert rows[-1]["departures"][0] == "06:15" and not rows[-1]["past_end_month"]
    return page


def main():
    fixture()
    print("[PASS] fixture hour and minute cells")
    run = subprocess.run([sys.executable, cli.__file__, "manly", "weekday", "--json"],
                         timeout=25, text=True, capture_output=True)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if run.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert len(data["results"]) in (1, 2)
    print("[PASS] live Manly departures", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
