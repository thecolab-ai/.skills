#!/usr/bin/env python3
"""Read the council map and verify its park records."""
import cli
from test_contract import fixtures

fixtures()
data = cli.lookup([])
if "error" in data:
    error = data["error"]
    if error["code"] in (4, 5):
        print("[SKIP]", error["message"])
        raise SystemExit(0)
    raise SystemExit(error["message"])
m = data["meta"]
assert m["returned"] == m["total"] > 0 and not m["partial"]
assert m["latest_data"] and all(r["park"] and r["description"] for r in data["results"])
print("[PASS]", m["total"], "mapped parks", m["latest_data"])
