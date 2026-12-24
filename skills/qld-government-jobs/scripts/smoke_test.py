#!/usr/bin/env python3
"""Check an archived reference and one live SmartJobs advertisement."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/ad.html").read_text()


def fixtures():
    row = cli.parse(SAMPLE, "QLD/710816/26", date(2026, 12, 23))
    assert row["title"] == "Senior Adviser" and row["classification"] == "AO6"
    assert row["workplace_location"] == "Brisbane Inner City"
    assert row["posted"] == "2026-12-17" and row["closes"] == "2027-01-08"


def main():
    fixtures()
    print("[PASS] fixture title, reference, location and dates")
    data = cli.lookup(["QLD/702262/26", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row, = data["results"]
    assert row["reference"] == "QLD/702262/26" and row["posted"] <= row["closes"]
    assert row["agency"] and data["meta"]["latest_data"] == row["posted"]
    print("[PASS] live", row["title"], row["closes"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
