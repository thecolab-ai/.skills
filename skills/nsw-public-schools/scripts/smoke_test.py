#!/usr/bin/env python3
"""Check a trimmed directory and one live postcode."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/schools.csv").read_bytes()
TODAY = date(2026, 12, 23)


def fixtures():
    data = cli.parse(SAMPLE.decode(), "Postcode", "2000", TODAY)
    assert data["meta"]["latest_data"] == "2026-10-02"
    assert data["meta"]["directory_records"] == 3 and data["meta"]["total"] == 2
    assert [r["School_code"] for r in data["results"]] == ["1937", "8147"]
    assert data["results"][0]["Town_suburb"] == "Millers Point"
    assert data["results"][1]["Street"] == "Macquarie Street"


def main():
    fixtures()
    print("[PASS] fixture school codes, address and extraction date")
    data = cli.lookup(["--postcode", "2000", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["meta"]["directory_records"] > 2000
    assert data["meta"]["total"] == len(data["results"]) > 0
    assert all(r["Postcode"] == "2000" for r in data["results"])
    print("[PASS] live school directory", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
