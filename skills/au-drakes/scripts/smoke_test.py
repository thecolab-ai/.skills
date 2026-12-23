#!/usr/bin/env python3
"""Check a trimmed locator record before one public query."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

ARGS = ["near", "-34.9285", "138.6007", "--km", "10", "--json"]


def check_fixture():
    raw = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/locations.json").read_text())
    with patch.object(cli.nzfetch, "fetch_json", return_value=raw):
        data = cli.lookup(ARGS)
    assert data["meta"]["source_url"] == cli.ROOT + "/stores/"
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["data_date"] is None
    row = data["results"][0]
    assert row["hours"]["Sunday"] == "Closed" and row["hours"]["Saturday"] is None
    assert row["time_zone"] == "Australia/Adelaide" and row["distance_km"] == 2.2
    return raw[0]


def main():
    check_fixture()
    print("[PASS] fixture: weekly hours, unknowns, location and provenance")
    data = cli.lookup(ARGS)
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            return 0
        print("[FAIL] live:", error["message"])
        return 1
    assert len(data["results"]) == data["meta"]["returned"] > 0
    assert any(r["state"] == "SA" and r["hours"]["Monday"] for r in data["results"])
    print("[PASS] live: Adelaide area hours,", len(data["results"]), "locations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
