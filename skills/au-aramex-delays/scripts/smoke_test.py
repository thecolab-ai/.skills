#!/usr/bin/env python3
"""Public-board fixture checks followed by one bounded live lookup."""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import cli

NOW = datetime.fromisoformat("2026-12-23T12:06:00+00:00")


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    page = json.loads(path.read_text(encoding="utf-8"))["html"]
    stamp, date, rows = cli.parse(page, NOW)
    assert date == "2026-12-21" and len(rows) == 2 and all(r["conflicting_days"] for r in rows)
    assert rows[0]["comment"] is None and rows[0]["postcode"] == "0800"
    return page


def main():
    fixture()
    print("[PASS] fixture duplicate tables and conflicting delays")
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
    if not data["results"]:
        assert data["meta"]["listed_rows"] == 0 and "No delays listed" in data["meta"]["warning"]
    assert data["meta"]["listed_rows"] == len(data["results"]) + data["meta"]["skipped_count"]
    print("[PASS] live Aramex delay rows", len(data["results"]), data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
