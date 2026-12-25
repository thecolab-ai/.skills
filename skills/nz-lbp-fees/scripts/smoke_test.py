#!/usr/bin/env python3
"""Check a trimmed page and the full live assessment schedule."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture class, combined fee, application fee and typo")
doc = cli.lookup([])
if "error" in doc:
    if doc["error"]["code"] in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        raise SystemExit(0)
    print("[FAIL] live", doc["error"]["message"])
    raise SystemExit(1)
m = doc["meta"]
assert 0 < len(doc["results"]) == m["returned"] == m["total"] - m["skipped_count"]
assert all(r["licensing_class"] and "standard_one_aop" in r for r in doc["results"])
print("[PASS] live LBP", m["returned"], "of", m["total"], "modified", m["latest_data"])
