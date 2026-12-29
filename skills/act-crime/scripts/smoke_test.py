#!/usr/bin/env python3
"""Check one live ACT district after the offline cases."""
import cli
from test_contract import fixtures

fixtures()
data = cli.lookup(["--area", "Inner North"])
if "error" in data:
    error = data["error"]
    if error["code"] in (4, 5):
        print("[SKIP]", error["message"])
        raise SystemExit(0)
    raise SystemExit(error["message"])
row = data["results"][0]
assert row["area"] == "Inner North" and row["counts"]
print("[PASS]", row["area"], data["meta"]["month"], row["published_total"])
