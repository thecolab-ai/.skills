#!/usr/bin/env python3
"""Verify the fixtures and request two live points."""
from test_contract import BOX, cli, fixtures

fixtures()
print("[PASS] fixture: AEST rollover, coordinates and paging")
data = cli.query(["--bbox", BOX, "--limit", "2", "--format", "geojson"])
if "error" in data:
    error = data["error"]
    if error["code"] in (4, 5):
        print("[SKIP] live:", error["message"])
        raise SystemExit(0)
    raise SystemExit("[FAIL] live: " + error["message"])
meta = data["meta"]
assert meta["total"] >= len(data["features"]) > 0
assert all(f["properties"]["LODGED_DATE"].endswith("+10:00") for f in data["features"])
print("[PASS] live:", meta["total"], "mapped features at", meta["latest_data"])
