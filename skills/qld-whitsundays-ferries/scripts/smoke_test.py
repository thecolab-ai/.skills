#!/usr/bin/env python3
"""Check offline transfer grids then the current Resort Connections page."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(path.read_text(encoding="utf-8"))["html"]
    tables, valid, stamp = cli.parse(page, datetime(2026, 12, 24, tzinfo=timezone.utc))
    assert str(valid) == "2026-12-01" and stamp == "2026-12-04T03:27:40+00:00"
    assert tables[4]["rows"][0]["Departs Daydream Island"] == "9:29am"
    assert tables[5]["rows"][0]["Arrives Airlie Beach"] == "9:44am"
    return page


def main():
    fixture()
    print("[PASS] fixture airport columns")
    run = subprocess.run([sys.executable, cli.__file__, "--json"],
                         timeout=25, text=True, capture_output=True)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if run.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert len(data["results"]) == len(cli.GROUPS) * 2
    print("[PASS] live ferry tables", data["meta"]["returned"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
