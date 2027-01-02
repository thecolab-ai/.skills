#!/usr/bin/env python3
"""Fixture checks, then a bounded live check of the newest report."""
from test_base import live
from test_contract import check_all


def main() -> int:
    check_all()
    print("[PASS] fixture reports, passages, stations and errors")
    listed = live("report list", "reports")
    if listed:
        assert listed["results"] or listed["meta"]["note"], listed
        print(f"[PASS] live report list, {len(listed['results'])} reports, newest {listed['meta'].get('latest_data')}")
    if listed and listed["results"]:
        said = live("newest report", "observations", "--topic", "fruit")
        if said:
            assert said["results"] and said["meta"]["reports_read"], said
            print(f"[PASS] live report text, {len(said['results'])} passages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
