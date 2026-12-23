#!/usr/bin/env python3
"""Check kennel markup and one live register."""
from pathlib import Path
import cli
from datetime import date

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/dogs.html").read_text()


def fixture():
    row, = cli.parse(BODY, date(2024, 12, 21))
    assert row["breed"] == "Example breed" and row["date_found"] == "2024-12-21"
    assert row["location_found"] == "Example Road, Nawton"


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run([])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"] and all(row["date_found"] for row in result["results"])
    print("[PASS] kennel rows", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
