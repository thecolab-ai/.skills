#!/usr/bin/env python3
"""Check the fixture before probing the latest monthly file once."""
from test_contract import cli, fixtures

fixtures()
print("[PASS] fixture: monthly links, source cells, unknowns, invalid inputs and outages")
data = cli.query(["rents", "2000"])
if "error" in data:
    error = data["error"]
    if error["code"] in (4, 5):
        print("[SKIP] live:", error["message"])
        raise SystemExit(0)
    raise SystemExit("[FAIL] live: " + error["message"])
meta = data["meta"]
assert meta["workbook_rows"] >= meta["lodgements"] > 0
assert meta["complete"] and meta["lodgements"] == sum(r["lodgements"] for r in data["results"])
assert all(r["postcode"] == "2000" for r in data["results"])
print("[PASS] live:", meta["latest_data"], meta["lodgements"], "lodgements for 2000")
