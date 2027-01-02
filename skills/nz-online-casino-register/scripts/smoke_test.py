#!/usr/bin/env python3
"""Saved pages first, then DIA's live list and timeline."""
from harness import live
from test_contract import check_fixtures

check_fixtures()
print("[PASS] fixture: names, addresses, look-alikes, status words, page changes and errors")
answer = live(["list"])
if answer:
    assert answer["results"] and answer["meta"]["status_on_page"]["licence_heading"]
    print("[PASS] live:", answer["meta"]["listed_total"], "online casinos listed, page updated", answer["meta"]["page_updated"])
dates = live(["timeline"])
if dates:
    assert dates["results"][0]["when"] == "1 May 2026"
    print("[PASS] live: licensing timeline")
