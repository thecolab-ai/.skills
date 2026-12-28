#!/usr/bin/env python3
"""Check offline table parsing and one live listing."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture price, licence and missing date")
response = cli.lookup(["search"])
if "error" in response:
    error = response["error"]
    if error["code"] in (4, 5):
        print("[SKIP]", error["message"])
        raise SystemExit(0)
    print("[FAIL]", error["message"])
    raise SystemExit(1)
assert len(response["results"]) == response["meta"]["total_listed"] > 0
assert all(row["number"] and row["location"] for row in response["results"])
print(f"[PASS] live AT listing, {response['meta']['total_listed']} moorings")
