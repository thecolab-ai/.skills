#!/usr/bin/env python3
"""Check both fixtures, then one bounded completed page."""
from test_contract import cli, fixtures

fixtures()
print("[PASS] fixture: both lists, null dates and pagination")
data = cli.query(["search", "completed", "--division", "Dickson", "--limit", "2"])
if "error" in data:
    error = data["error"]
    if error["code"] in (4, 5):
        print("[SKIP] live:", error["message"])
        raise SystemExit(0)
    raise SystemExit("[FAIL] live: " + error["message"])
meta = data["meta"]
assert meta["total"] >= len(data["results"]) > 0
assert all(row["DIVISION"] == "DICKSON" and row["DA_NUMBER"] for row in data["results"])
print("[PASS] live:", meta["total"], "completed Dickson records at", meta["latest_data"])
