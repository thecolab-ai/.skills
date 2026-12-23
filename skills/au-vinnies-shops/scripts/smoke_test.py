#!/usr/bin/env python3
"""Check an offline directory and one live shop."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
LIST, INDEX, SHOP = [(ROOT / "tests/fixtures" / name).read_text(encoding="utf-8")
                     for name in ("list.html", "index.xml", "shop.html")]


def fixture():
    row, = cli.listings(LIST, "QLD", INDEX)
    assert row["name"] == "Vinnies Wynnum" and row["postcode"] == "4178"
    detail = cli.displayed(SHOP, row["url"])
    assert detail["displayed_hours"]["Sunday"] == "9:00 AM - 2:00 PM"
    assert detail["public_holidays"] == "Closed"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture branch links, dates and hours")
    result = cli.run(["VIC", "--shop", "vinnies-wendouree"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        raise SystemExit(0 if skip else 1)
    row, = result["results"]
    assert row["name"] and len(row["displayed_hours"]) == 7
    print("[PASS] live directory, sitemap and shop hours")
