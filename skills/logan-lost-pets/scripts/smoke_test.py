#!/usr/bin/env python3
"""Read the current public register."""
import cli
from test_contract import fixtures

fixtures()
data = cli.lookup([])
if "error" in data:
    error = data["error"]
    if error["code"] in (4, 5) or (error["code"] == 2 and data["meta"].get("total") == 0):
        print("[SKIP]", error["message"])
        raise SystemExit(0)
    raise SystemExit(error["message"])
m = data["meta"]
assert m["returned"] + m["skipped_count"] == m["total"]
if not m["total"]:
    assert not data["results"] and "No impounded animals listed" in m["note"]
assert m["latest_data"] and all(r["kennel_number"] and r["date_impounded"] for r in data["results"])
print("[PASS]", m["returned"], "of", m["total"], "listings", m["latest_data"])
