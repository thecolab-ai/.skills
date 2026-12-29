#!/usr/bin/env python3
"""Check fixtures and read the two visitor information pages."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture admission, exceptions, feeding times and local rates")
data = cli.lookup([])
if "error" in data:
    error = data["error"]
    if error["code"] in (4, 5):
        print("[SKIP]", error["message"])
        raise SystemExit(0)
    print("[FAIL]", error["message"])
    raise SystemExit(1)
row, = data["results"]
assert row["admission"] and row["keeper_talks"] and row["local_rates"]["conditions"]
print("[PASS] live admission and talks", len(row["admission"]), len(row["keeper_talks"]))
