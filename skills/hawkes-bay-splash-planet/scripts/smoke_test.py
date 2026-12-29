#!/usr/bin/env python3
"""Verify fixtures before bounded, sequential public page checks."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture dates, restrictions and exceptions")
for command in cli.URLS:
    data = cli.lookup([command])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", command, error["message"])
            break
        print("[FAIL]", command, error["message"])
        raise SystemExit(1)
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == len(data["results"])
    assert data["results"] and all(row["notices"] for row in data["results"])
    print("[PASS] live", command, len(data["results"]))
