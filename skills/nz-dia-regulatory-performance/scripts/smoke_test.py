#!/usr/bin/env python3
"""Saved pages first, then the live report."""
from harness import live
from test_contract import check_fixtures

check_fixtures()
print("[PASS] fixture: measures, notes, marks, spending, years without tables and errors")
answer = live(["measures", "--year", "2025/26"])
if answer:
    rows = {row["id"]: row for row in answer["results"]}
    assert len(rows) == 135 and rows["2.75"]["actual"] == "78%" and rows["2.70"]["actual"] == "90%"
    print("[PASS] live: all 135 measures of 2025/26")
newest = live(["categories"])
if newest:
    assert newest["meta"]["report_year"] >= "2025/26" and newest["results"]
    print("[PASS] live: newest report is", newest["meta"]["report_year"])
