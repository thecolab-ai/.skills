#!/usr/bin/env python3
"""Public-board fixture checks followed by one bounded live lookup."""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import cli

NOW = datetime.fromisoformat("2026-12-23T10:47:00+00:00")


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    page = data["html"]
    updated, rows = cli.parse(page, "Expected Arrivals", NOW)
    assert updated.isoformat() == "2026-12-23T21:10:00+11:00"
    assert len(rows) == 1 and rows[0]["time"] == "2026-12-24T02:31:00+11:00"
    assert rows[0]["origin"] == "Hobart"
    return page


def main():
    fixture()
    print("[PASS] fixture expected arrival and board update")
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
    assert data["meta"]["board"] == "Expected Departures"
    assert all(r["time"].endswith(("+10:00", "+11:00")) and r["ship"] for r in data["results"])
    print("[PASS] live Ports Victoria departures", len(data["results"]), data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
