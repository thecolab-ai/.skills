#!/usr/bin/env python3
"""Run the fixture suite then request the regular section once."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture service boundaries, conditions, dates and errors")
data = cli.lookup(["services"])
if "error" in data:
    error = data["error"]
    if error["code"] in (4, 5):
        print("[SKIP]", error["message"])
        raise SystemExit(0)
    print("[FAIL]", error["message"])
    raise SystemExit(1)
assert data["results"] and len(data["results"]) == data["meta"]["listed"]
assert all(r["service"] and r["details"] for r in data["results"])
print("[PASS] live services", data["meta"]["listed"], data["meta"]["latest_data"])
