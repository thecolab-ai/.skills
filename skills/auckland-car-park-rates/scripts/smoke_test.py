#!/usr/bin/env python3
"""Check both AT layouts offline and one live car park page."""
from pathlib import Path
import cli

SAMPLES = Path(__file__).resolve().parents[1] / "tests/fixtures"
CIVIC = (SAMPLES / "civic.html").read_text()
UPPER = (SAMPLES / "upper.html").read_text()


def fixtures():
    civic = cli.parse(CIVIC, "civic")
    assert len(civic["bands"]) == 4 and civic["bands"][1]["rates"] == ["$9 flat fee applies."]
    assert civic["operating_hours"][-1] == "Closed on example day"
    upper = cli.parse(UPPER, "upper-queen")
    assert upper["bands"][0]["time"] == "7am to 6pm" and upper["address_and_entry"] == ["1 Sample Street"]
    assert upper["restrictions"] == ["Example access restriction."]


def main():
    fixtures()
    print("[PASS] fixture hourly rates, holiday closure and embedded schedule")
    data = cli.read(["civic"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["meta"]["total_bands"] == 4 and data["results"][0]["operating_hours"]
    print("[PASS] live Auckland Civic casual schedule")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
