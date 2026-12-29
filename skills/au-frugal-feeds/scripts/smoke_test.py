#!/usr/bin/env python3
"""Check fixtures then read a single page of Deals announcements."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture timestamps, coverage, headline text and errors")
data = cli.lookup(["recent"])
if "error" in data:
    error = data["error"]
    if error["code"] in (4, 5):
        print("[SKIP]", error["message"])
        raise SystemExit(0)
    print("[FAIL]", error["message"])
    raise SystemExit(1)
assert data["results"] and data["meta"]["paging_complete"]
assert len(data["results"]) == data["meta"]["listed"]
print("[PASS] live Deals headlines", len(data["results"]), data["meta"]["latest_data"])
