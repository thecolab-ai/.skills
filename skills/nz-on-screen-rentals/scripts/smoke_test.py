#!/usr/bin/env python3
"""Check offline and public listings without touching playback."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture price, genres and unknowns")
data = cli.lookup([])
if "error" in data:
    error = data["error"]
    if error["code"] in (4, 5):
        print("[SKIP]", error["message"])
        raise SystemExit(0)
    print("[FAIL]", error["message"])
    raise SystemExit(1)
assert len(data["results"]) == data["meta"]["returned"]
assert not data["results"] or any(r["price_display"] for r in data["results"])
print("[PASS] live rental listings", len(data["results"]))
