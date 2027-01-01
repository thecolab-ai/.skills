#!/usr/bin/env python3
"""Check the profile fixture and the public index."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture aircraft and specifications")
data = cli.lookup(["search"])
if "error" in data:
    error = data["error"]
    if error["code"] in (4, 5):
        print("[SKIP]", error["message"])
        raise SystemExit(0)
    print("[FAIL]", error["message"])
    raise SystemExit(1)
assert len(data["results"]) == data["meta"]["returned"] > 0
assert all(r["slug"] and r["title"] and r["url"] for r in data["results"])
print("[PASS] live aircraft index", len(data["results"]))
