#!/usr/bin/env python3
"""Check the sample and one live regional workbook."""
import cli
from test_contract import fixtures

fixtures()
data = cli.lookup(["major", "Greater Sydney"])
if "error" in data:
    error = data["error"]
    if error["code"] in (4, 5):
        print("[SKIP]", error["message"])
        raise SystemExit(0)
    raise SystemExit(error["message"])
assert data["results"] and len(data["results"]) == data["meta"]["total"]
print("[PASS]", data["meta"]["area"], data["meta"]["latest_data"], len(data["results"]))
