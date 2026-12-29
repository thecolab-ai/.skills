#!/usr/bin/env python3
"""Public-board fixture checks followed by one bounded live lookup."""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import cli

NOW = datetime.fromisoformat("2026-12-23T11:06:00+00:00")


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    _, _, _, rows, skipped = cli.parse_feed(data, NOW)
    assert not skipped
    assert len(rows) == 2 and rows[0]["direction"] == "arrivals"
    assert rows[0]["estimated"] == "2026-12-24T00:40:00+09:30" and rows[1]["estimated"] is None
    assert rows[1]["public_status"] is None and rows[0]["gate"] is None
    return data


def main():
    fixture()
    print("[PASS] fixture midnight estimate and missing status")
    p = subprocess.run([sys.executable, cli.__file__, "departures", "--json"],
                       timeout=25, text=True, capture_output=True)
    data = json.loads(p.stdout)
    if p.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if p.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"])
    assert all(r["direction"] == "departures" and r["scheduled"].endswith("+09:30")
               for r in data["results"])
    print("[PASS] live Darwin departures", len(data["results"]), data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
