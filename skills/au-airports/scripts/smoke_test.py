#!/usr/bin/env python3
"""Check a trimmed directory and one live code lookup."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = cli.parse(data["html"], data["csv"], datetime(2026, 12, 23, tzinfo=timezone.utc))
    assert len(rows) == 4 and rows[0]["iata_code"] == "SYD"
    assert rows[-1]["elevation_ft"] is None and rows[-1]["iata_code"] is None
    return data


def main():
    fixture()
    print("[PASS] fixture missing fields and codes")
    run = subprocess.run([sys.executable, cli.__file__, "--code", "SYD", "--json"],
                         timeout=35, text=True, capture_output=True)
    data = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if run.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    if data["meta"]["country_rows"]:
        assert any(r["icao_code"] == "YSSY" and r["state"] == "NSW" for r in data["results"])
    else:
        assert not data["results"] and "No airports listed" in data["meta"]["warning"]
    print("[PASS] live SYD and country count", data["meta"]["country_rows"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
