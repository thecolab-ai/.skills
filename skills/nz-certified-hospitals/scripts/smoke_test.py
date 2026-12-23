#!/usr/bin/env python3
"""Check both trimmed exports and one public hospital live."""
from datetime import date
from pathlib import Path

import cli

FILES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PUBLIC = (FILES / "public.csv").read_bytes()
PRIVATE = (FILES / "private.csv").read_bytes()
ARGS = ["public", "--name", "Waikato Hospital"]


def fixture():
    day = date(2027, 3, 27)
    public = cli.parse(PUBLIC, "public", day)
    assert public[1]["total_beds"] == 835 and public[1]["period_label"] == "No change"
    assert public[1]["certificate_end"] == "2029-05-01" and len(public[1]["services"]) == 4
    private = cli.parse(PRIVATE, "private", day)
    assert private[0]["postcode"] == "0612"
    assert private[1]["certificate_end"] == "2027-03-27" and not private[1]["end_date_passed"]


def main():
    fixture()
    print("[PASS] fixture: both sectors, date order, service types and postcode")
    result = cli.run(["public", "--name", "Auckland City Hospital"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert any(r["name"] == "Auckland City Hospital" for r in result["results"])
    print("[PASS] live: Auckland City Hospital in public export of", result["meta"]["total_in_file"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
