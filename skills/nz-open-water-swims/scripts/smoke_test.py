#!/usr/bin/env python3
"""Check all calendar pages without following any organiser links."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture calendar including second page")
doc = cli.lookup([])
if "error" in doc:
    if doc["error"]["code"] in (4, 5):
        print("[SKIP]", doc["error"]["message"])
        raise SystemExit(0)
    print("[FAIL]", doc["error"]["message"])
    raise SystemExit(1)
meta = doc["meta"]
assert meta["paging_complete"] and len(doc["results"]) == meta["total"] - meta["skipped_count"]
print("[PASS] live calendar", meta["returned"], "of", meta["total"], "listings across", meta["pages"], "pages")
