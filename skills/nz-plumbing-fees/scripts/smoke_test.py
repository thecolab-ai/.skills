#!/usr/bin/env python3
"""Check all sections in the current Board schedule."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture registration, levy, examples, units and period")
doc = cli.lookup([])
if "error" in doc:
    if doc["error"]["code"] in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        raise SystemExit(0)
    print("[FAIL] live", doc["error"]["message"])
    raise SystemExit(1)
m = doc["meta"]
fees = [r for s in doc["results"] for b in s["blocks"] for r in b.get("rows", [])]
assert 0 < len(fees) == m["returned"] == m["total"] - m["skipped_count"]
assert all(r["label"] and r["fee"] for r in fees)
print("[PASS] live PGDB", m["returned"], "of", m["total"], "effective", m["latest_data"])
