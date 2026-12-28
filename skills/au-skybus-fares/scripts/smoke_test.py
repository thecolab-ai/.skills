#!/usr/bin/env python3
"""Check SkyBus fare price cells, then one live route."""
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
SAMPLE = (ROOT / "avalon-city.html").read_text()
CITY = (ROOT / "melbourne-city.html").read_text()


def fixtures():
    rows, _ = cli.parse(CITY, "melbourne-city")
    assert rows[0]["one_way_aud"] == "25.90" and rows[0]["return_aud"] == "43.40"
    assert rows[-1]["ticket"] == "10 trip" and rows[-1]["return_aud"] is None
    rows, notes = cli.parse(SAMPLE, "avalon-city")
    assert rows[-1]["ticket"] == "Child*" and rows[-1]["return_aud"] == "11.00"
    assert "calling" in notes[0]
    print("[PASS] fixture fares, discounts and child conditions")


if __name__ == "__main__":
    fixtures()
    result = cli.run(["peninsula"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            raise SystemExit(0)
        print("[FAIL]", error["message"])
        raise SystemExit(error["code"])
    assert result["meta"]["total"] == len(result["results"]) > 0
    assert all(r["destinations"] for r in result["results"])
    print("[PASS] live Peninsula fares", result["meta"]["total"])
