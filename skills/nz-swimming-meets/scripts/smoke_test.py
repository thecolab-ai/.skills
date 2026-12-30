#!/usr/bin/env python3
"""Exercise the published calendar."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture calendar, inclusive dates and search")
doc = cli.lookup([])
if "error" in doc:
    if doc["error"]["code"] in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        raise SystemExit(0)
    print("[FAIL] live", doc["error"]["message"])
    raise SystemExit(1)
m = doc["meta"]
assert len(doc["results"]) == m["returned"] == m["total"] - m["skipped_count"]
assert m["paging_complete"] and (not m["total"] or m["latest_data"])
print("[PASS] live calendar", m["returned"], "of", m["total"], "last date", m["latest_data"])
