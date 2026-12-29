#!/usr/bin/env python3
"""Check dates and coverage in the NSW consultation finder."""
import json
from datetime import datetime, timezone
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "index.json"


def check_fixture():
    data = json.loads(SAMPLE.read_text(encoding="utf-8"))
    rows = cli.parse(data, datetime(2026, 12, 23, tzinfo=timezone.utc))
    assert len(rows) == 3
    assert rows[0]["regions"] == ["Sydney"] and rows[0]["start_date"] == "2026-12-03"
    assert rows[0]["end_date"] == "2026-12-24"
    assert rows[1]["statewide"] and len(rows[1]["agencies"]) == 2
    assert rows[2]["end_date"] == "2027-08-20"


def main():
    check_fixture()
    print("[PASS] fixture: regions, agencies and Sydney dates")
    data = cli.run(["find"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert data["meta"]["total"] == len(data["results"])
    assert all(r["url"].startswith(cli.URL + "/") for r in data["results"])
    print("[PASS] live:", data["meta"]["total"], "consultations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
