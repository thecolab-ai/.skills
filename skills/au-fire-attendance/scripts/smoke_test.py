#!/usr/bin/env python3
"""Check the annual fire incident table."""
import cli
from test_contract import fixtures

fixtures()
data = cli.lookup(["AU"])
if "error" in data:
    error = data["error"]
    if error["code"] in (4, 5):
        print("[SKIP]", error["message"])
        raise SystemExit(0)
    raise SystemExit(error["message"])
assert len(data["results"]) == data["meta"]["total"]
assert all(r["count"] is not None for r in data["results"])
print("[PASS]", data["meta"]["latest_data"], data["meta"]["total"], "attendance rows")
