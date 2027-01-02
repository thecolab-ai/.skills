#!/usr/bin/env python3
"""Saved workbooks first, then the live 2025 and 2013 workbooks."""
from harness import live
from test_contract import check_fixtures

check_fixtures()
print("[PASS] fixture: councils, wards, uncontested seats, source mistakes, lost files and errors")
answer = live(["council", "Hamilton", "--type", "mayor", "--year", "2025,2013"])
if answer:
    assert [(item["voters"], item["turnout_percent"]) for item in answer["results"]] == [(38063, 33.0), (37276, 38.3)]
    print("[PASS] live: Hamilton's mayoral turnout in 2025 and 2013")
