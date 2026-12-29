#!/usr/bin/env python3
"""Exercise offline fixtures before reading one specials collection."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture variants, filters, pagination, schema and failures")
data = cli.lookup(["weekly"])
if "error" in data:
    error = data["error"]
    if error["code"] in (4, 5):
        print("[SKIP]", error["message"])
        raise SystemExit(0)
    print("[FAIL]", error["message"])
    raise SystemExit(1)
assert data["meta"]["paging_complete"]
if not data["results"]:
    assert data["meta"]["listed_products"] == 0 and "No products listed" in data["meta"]["note"]
assert len(data["results"]) == data["meta"]["listed_variants"]
print("[PASS] live weekly variants", len(data["results"]))
