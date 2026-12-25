#!/usr/bin/env python3
"""Check listing and performance fixtures and the current first page."""
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def fixture():
    rows, info = cli.search(SAMPLE["listing"], "Test", 1)
    assert rows[0]["access_labels"] == ["Example label"] and info["total"] == 1
    assert rows[0]["end_date"] == "2027-01-04" and rows[0]["title"] == "Test & Example"
    times, info = cli.sessions(SAMPLE["sessions"], ZoneInfo(cli.ZONE))
    assert info["total"] == 2 and times[1]["start"] == "2027-01-03T19:00+10:30"


def main():
    fixture()
    print("[PASS] fixture calendar and performance times")
    data = cli.lookup(["search"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert data["meta"]["total"] >= len(data["results"]) > 0
    assert all(r["venue"] and r["start_date"] <= r["end_date"] for r in data["results"])
    print("[PASS] live programme", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
