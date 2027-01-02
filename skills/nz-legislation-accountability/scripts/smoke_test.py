#!/usr/bin/env python3
"""Saved pages first, then the three live lists and one live statement."""
from harness import live
from test_contract import STATEMENT, check_fixtures

check_fixtures()
print("[PASS] fixture: three agency lists, document pages, filters, partial answers and errors")
answer = live(["list"])
if answer:
    assert answer["results"] and len(answer["meta"]["coverage"]) + answer["meta"]["skipped_count"] >= 3
    print("[PASS] live:", answer["meta"]["records_read"], "documents from", len(answer["meta"]["coverage"]), "agencies")
one = live(["read", STATEMENT])
if one:
    assert one["results"][0]["regulatory_id"] == "REG-1929" and one["results"][0]["text"]
    print("[PASS] live: Health's statement REG-1929")
