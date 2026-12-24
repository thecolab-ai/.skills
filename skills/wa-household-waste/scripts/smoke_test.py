#!/usr/bin/env python3
"""Validate the complete public directory in a single request."""
import cli
from test_contract import check_sites

if __name__ == "__main__":
    check_sites()
    print("[PASS] offline checks")
    data = cli.run([])
    if "error" in data:
        code = data["error"]["code"]
        print("[SKIP]" if code in (4, 5) else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if code in (4, 5) else code)
    assert data["meta"]["total"] == len(data["results"])
    print("[PASS]", len(data["results"]), "permanent facilities across both tables")
