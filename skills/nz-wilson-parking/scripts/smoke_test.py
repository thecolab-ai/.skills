#!/usr/bin/env python3
"""Check a trimmed tariff grid and a public Wilson location."""
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (ROOT / "park.html").read_text()
INDEX = (ROOT / "index.xml").read_text()
SITE_PATH = "test/cbd/Example-road-"


def fixtures():
    links = cli.directory(INDEX)
    assert len(links) == 2 and links[0]["key"] == SITE_PATH
    products, site = cli.schedule(PAGE, links[0]["url"])
    assert site["opening_hours"]["Friday"] == ["Open all day", "Access via ramp"]
    quote, casual = products
    assert not quote["bands"] and casual["conditions"] == "Monday & Friday Exit by 1pm."
    assert casual["bands"][1]["prices"] == {"ParkMate": "$8.25", "Machine": "$9.50"}


def main():
    fixtures()
    print("[PASS] fixture payment columns and conditions")
    data = cli.read(["rates", "dunedin/dunedin-cbd/upper-moray-place"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["results"] and data["meta"]["opening_hours"]
    print("[PASS] live Dunedin schedule")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
