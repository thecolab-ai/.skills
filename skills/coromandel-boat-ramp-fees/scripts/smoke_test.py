#!/usr/bin/env python3
"""Check offline table parsing and one live listing."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture ramps and permit fees")
response = cli.lookup([])
if "error" in response:
    error = response["error"]
    if error["code"] in (4, 5):
        print("[SKIP]", error["message"])
        raise SystemExit(0)
    print("[FAIL]", error["message"])
    raise SystemExit(1)
assert not response["meta"]["partial"], response["meta"]["skipped"]
assert len(response["results"]) == response["meta"]["total"] > 0
assert all(row["ramp"] and row["area"] for row in response["results"])
print(f"[PASS] live council ramps, {response['meta']['total']} ramps")
