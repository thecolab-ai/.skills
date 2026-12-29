#!/usr/bin/env python3
"""Check one live statewide query and the trimmed local fixture."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture grouped results, totals and suppressed values")
data = cli.lookup(["--area", "NSW"])
if "error" in data:
    error = data["error"]
    if error["code"] in (4, 5):
        print("[SKIP]", error["message"])
        raise SystemExit(0)
    raise SystemExit(error["message"])
assert data["results"] and len(data["results"]) == data["meta"]["returned"]
assert data["meta"]["overall"] or data["meta"]["partial"]
print("[PASS] live", data["meta"]["area"], data["meta"]["latest_data"], len(data["results"]))
