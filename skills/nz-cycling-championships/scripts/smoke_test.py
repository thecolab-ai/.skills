#!/usr/bin/env python3
"""Offline and live calendar checks."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture calendar labels")
doc = cli.lookup([])
if "error" in doc:
    if doc["error"]["code"] in (4, 5):
        print("[SKIP]", doc["error"]["message"])
        raise SystemExit(0)
    print("[FAIL]", doc["error"]["message"])
    raise SystemExit(1)
meta = doc["meta"]
assert meta["paging_complete"] and len(doc["results"]) == meta["total"] - meta["skipped_count"] > 0
assert any(r["date_label"] for r in doc["results"])
print("[PASS] live national events", meta["returned"], "of", meta["total"])
