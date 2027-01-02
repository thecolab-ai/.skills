#!/usr/bin/env python3
"""Fixture checks, then two bounded live reads of the newest workbooks."""
from test_base import live
from test_contract import check_all


def main() -> int:
    check_all()
    print("[PASS] fixture grants, regions, odd cells and errors")
    country = live("national grants", "grants", "--item", "total")
    if country:
        assert country["results"][0]["grants"] > 0 and country["results"][0]["amount_nzd"] > 0, country
        print(f"[PASS] live national hardship grants, {country['results'][0]['quarter']}")
    regions = live("regional grants", "regions", "--item", "food")
    if regions:
        assert len(regions["results"]) == 12 and "partial" not in regions["meta"], regions
        print("[PASS] live food grants for 12 regions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
