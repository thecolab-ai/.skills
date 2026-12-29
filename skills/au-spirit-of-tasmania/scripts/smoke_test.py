#!/usr/bin/env python3
"""Public-board fixture checks followed by one bounded live lookup."""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import cli

NOW = datetime.fromisoformat("2025-01-01T04:01:00+00:00")


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    # Expand the trimmed sample to the actual 14-day window.
    for route in data["directions"].values():
        for i in range(1, 14):
            route["sailings"].append(dict(date=f"2025-01-{i+1:02d}", date_unix=data["from_unix"] + i*86400,
                                          day=None, night=None))
    _, rows, skipped = cli.parse_feed(data, NOW)
    assert len(rows) == 2 and rows[0]["scheduled_arrive"] == "2025-01-02T07:00:00"
    assert rows[1]["cancelled"] and rows[0]["estimated_arrive"] is None
    return data


def main():
    fixture()
    print("[PASS] fixture overnight arrival and cancellation")
    p = subprocess.run([sys.executable, cli.__file__, "--json"],
                       timeout=25, text=True, capture_output=True)
    data = json.loads(p.stdout)
    if p.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if p.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"])
    for origin in {"Geelong", "Devonport"} - {r["origin"] for r in data["results"]}:
        assert "No sailings listed" in data["meta"]["warning"] and origin in data["meta"]["warning"]
    print("[PASS] live sailings", len(data["results"]), data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
