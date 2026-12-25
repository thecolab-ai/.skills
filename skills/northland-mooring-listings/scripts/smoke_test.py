#!/usr/bin/env python3
"""Check listing filters and the full default index."""
import cli
from test_contract import fixtures

fixtures()
print("[PASS] fixture NRC paging and prices")
response = cli.lookup([])
if "error" in response:
    error = response["error"]
    if error["code"] in (4, 5):
        print("[SKIP]", error["message"])
        raise SystemExit(0)
    print("[FAIL]", error["message"])
    raise SystemExit(1)
assert len(response["results"]) == response["meta"]["total"] > 0
assert all(row["sale"] or row["rent"] for row in response["results"])
print(f"[PASS] live NRC listings, {response['meta']['total']} ads in {response['meta']['pages']} pages")
