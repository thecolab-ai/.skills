#!/usr/bin/env python3
"""Saved pages first, then one look at each live DIA page."""
from harness import live
from test_contract import check_fixtures

check_fixtures()
print("[PASS] fixture: OIA responses, releases, briefing titles, filters, odd rows and errors")
answer = live(["search", "passport"])
if answer:
    assert answer["meta"]["records_read"] > 3000 and answer["results"]
    print("[PASS] live: both DIA pages read,", answer["meta"]["matches"], "entries about passports")
row = live(["ref", "2526-0568"])
if row:
    assert row["results"][0]["date"] == "2026-12-14" and row["results"][0]["files"]
    print("[PASS] live: OIA response 2526-0568 with its files")
