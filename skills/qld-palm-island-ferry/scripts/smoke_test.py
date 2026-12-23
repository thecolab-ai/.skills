#!/usr/bin/env python3
"""Check an offline sample and the live Palm Island timetable."""
import json
from pathlib import Path
import subprocess
import sys

import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(path.read_text(encoding="utf-8"))["html"]
    rows, notes, stamp = cli.parse(page)
    assert rows[-1]["notice"] == "CHRISTMAS DAY NO SERVICE"
    assert stamp == "2026-12-22T11:51:16+10:30" and len(notes) == 2
    return page


def main():
    fixture()
    print("[PASS] fixture timetable rows")
    run = subprocess.run([sys.executable, cli.__file__, "--json"],
                         timeout=25, text=True, capture_output=True)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if run.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert len(data["results"]) == data["meta"]["total"] > 0
    print("[PASS] live Palm Island timetable rows", data["meta"]["returned"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
