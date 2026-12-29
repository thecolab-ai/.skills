#!/usr/bin/env python3
"""Check the admission fixture and one public admission page."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture fares and hours")
data = cli.lookup([])
if "error" in data:
    error = data["error"]
    if error["code"] in (4, 5):
        print("[SKIP]", error["message"])
        raise SystemExit(0)
    print("[FAIL]", error["message"])
    raise SystemExit(1)
assert len(data["results"]) == data["meta"]["returned"] > 0
assert data["meta"]["regular_hours"]["final_entry"] and data["meta"]["family_pass_excludes"]
print("[PASS] live admission", len(data["results"]), "prices")
