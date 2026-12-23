#!/usr/bin/env python3
"""Public-board fixture checks followed by one bounded live lookup."""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import cli

NOW = datetime.fromisoformat("2026-12-23T09:00:00+00:00")


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = cli.parse_feed(data, NOW)
    assert len(rows) == 2 and rows[0]["direction"] == "arrivals"
    assert rows[0]["baggage"] == "4" and rows[1]["baggage"] is None
    assert rows[0]["public_status"] is None and rows[1]["gate"] == "3"
    return data


def main():
    fixture()
    print("[PASS] fixture gate, baggage and missing status")
    p = subprocess.run([sys.executable, cli.__file__, "departures", "--airport", "CNS", "--json"],
                       timeout=25, text=True, capture_output=True)
    data = json.loads(p.stdout)
    if p.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if p.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"]) > 0
    assert all(r["airport"] == "CNS" and r["direction"] == "departures" and r["scheduled"].endswith("+10:00")
               for r in data["results"])
    print("[PASS] live Cairns departures", len(data["results"]), data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
