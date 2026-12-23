#!/usr/bin/env python3
"""Check the report format and one bounded lookup."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
REPORT = (FIXTURES / "space.xml").read_bytes()
MAP_SAMPLE = json.loads((FIXTURES / "parks.json").read_text())


def check_fixture():
    parks = cli.parse_parks(MAP_SAMPLE)
    assert len(parks) == 2 and parks["52476"]["longitude"] == 138.6
    row = cli.read_report(REPORT, "Rundle Street", datetime(2026, 12, 23, 21, 14))
    assert row["free_spaces"] == 491 and row["count_state"] == "reported"
    print("[PASS] fixture UPark coordinates and timestamped XML count")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--name", "Rundle Street", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] {data['error']['message']}")
        return 1
    row, = data["results"]
    assert row["id"] == "52476" and row["reported_at"]
    assert row["source_url"].endswith("Rundle+Street.xml")
    if row["free_spaces"] is None:
        print("[FAIL] live Rundle Street report clock outside freshness window")
        return 1
    assert row["free_spaces"] >= 0
    print("[PASS] live Rundle Street report and map identity")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
