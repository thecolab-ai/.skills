#!/usr/bin/env python3
"""Saved files first, then the newest live disclosure and one from the archive."""
from harness import live
from test_contract import check_fixtures

check_fixtures()
print("[PASS] fixture: three workbook layouts, notes, missing figures, partial answers and errors")
newest = live(["totals"])
if newest:
    whole = [row for row in newest["results"] if row["whole_executive"]]
    assert whole and whole[-1]["internal_subtotal"] > 100_000 and "conflict" not in newest["meta"]["quarters"][0]
    print("[PASS] live: totals for the quarter ending", newest["meta"]["latest_data"])
older = live(["minister", "Ardern", "--ending", "2022-03"])
if older:
    assert older["results"][0]["internal_subtotal"] == 20661
    print("[PASS] live: archive quarter ending 2022-03")
