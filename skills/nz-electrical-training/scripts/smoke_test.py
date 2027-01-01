#!/usr/bin/env python3
"""Check the full public provider list."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture region, courses, notes and cumulative pages")
doc = cli.lookup([])
if "error" in doc:
    if doc["error"]["code"] in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        raise SystemExit(0)
    print("[FAIL] live", doc["error"]["message"])
    raise SystemExit(1)
m = doc["meta"]
assert len(doc["results"]) == m["returned"] == m["total"] - m["skipped_count"]
assert all(r["provider"] and r["courses"] for r in doc["results"]) and m["paging_complete"]
print("[PASS] live EWRB", m["returned"], "of", m["total"], "pages", len(m["pages"]))
