#!/usr/bin/env python3
"""Fixture checks, then bounded live reads of the newest items and one advice register."""
from test_contract import check_fixtures
from offline import live


def main() -> int:
    check_fixtures()
    print("[PASS] fixture feeds, search, pages and registers")
    newest = live("newest items", "recent")
    if newest:
        assert {x["kind"] for x in newest["results"]} == {"news", "publications", "releases"}
        assert newest["meta"]["latest_data"] >= "2026-12-23"
    april = live("advice sent in April 2026", "advice", "--month", "2026-04", "--minister", "health")
    if april:
        assert april["meta"]["full_list"] and len(april["results"]) >= 40
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
