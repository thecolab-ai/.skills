#!/usr/bin/env python3
"""Check member fees and two distinct lists."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/prices.html").read_text()


def fixtures():
    (car, trailer, bike), notes = cli.pricing(SAMPLE)
    assert car["aa_member"] == "$12" and car["non_member"] == "$34"
    assert "$11" in car["premium_note"] and bike["aa_member"] == "$10"
    assert trailer["non_member"] == "Prices vary by location." and len(notes) == 3
    drive, book = cli.locations(SAMPLE)
    assert drive["mode"] == "drive-in" and drive["url"].endswith("?location=example-station")
    assert book["area"] == "South" and book["mode"] == "bookable"


def main():
    fixtures()
    print("[PASS] fixture vehicle categories and locations")
    data = cli.read(["--location", "Auckland"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(data["results"]) == 3 and data["meta"]["locations"]
    print("[PASS] live WoF fees and Auckland location labels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
