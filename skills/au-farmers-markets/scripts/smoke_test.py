#!/usr/bin/env python3
"""Check a trimmed locator record before one public query."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ARGS = ["near", "-33.8688", "151.2093", "--json"]


def check_fixture():
    raw = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/locations.json").read_text())
    with patch.object(cli, "fetch_json", return_value=raw):
        data = cli.lookup(ARGS)
    assert data["meta"]["source_url"] == cli.ROOT + "/find-a-market/"
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["data_date"] is None
    row = data["results"][0]
    assert row["hours"]["Sunday"] == "8:30 AM - 12:30 PM" and row["schedule_warning"] is None
    assert row["market_days"] == "1st & 3rd Sundays" and row["store"] == "Example Farmers’ Market"
    return raw[0]


def main():
    check_fixture()
    print("[PASS] fixture: recurrence, hours, location and provenance")
    data = cli.lookup(ARGS)
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            return 0
        print("[FAIL] live:", error["message"])
        return 1
    assert len(data["results"]) == data["meta"]["returned"] > 0
    assert any(r["state"] == "NSW" and r["hours"] for r in data["results"])
    print("[PASS] live: Sydney area hours,", len(data["results"]), "locations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
