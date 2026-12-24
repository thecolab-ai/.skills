#!/usr/bin/env python3
"""Public-board fixture checks followed by one bounded live lookup."""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import cli

NOW = datetime.fromisoformat("2026-12-31T12:06:00+00:00")


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(path.read_text(encoding="utf-8"))["html"]
    board = cli.parse(page, NOW.date())
    assert board["arrivals"][0]["actual_column"] == "01-Jan 00:20"
    assert board["departures"][0]["public_status"] is None
    return page


def main():
    fixture()
    print("[PASS] fixture year boundary, future Actual and blank status")
    p = subprocess.run([sys.executable, cli.__file__, "departures", "--json"],
                       timeout=25, text=True, capture_output=True)
    data = json.loads(p.stdout)
    if p.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if p.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"]) > 0
    assert data["meta"]["partial"] and data["meta"]["freshness_unknown"]
    print("[PASS] live Avalon departures", len(data["results"]), data["meta"]["scheduled_dates"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
