#!/usr/bin/env python3
"""Verify the fixtures and compare public mooring lists live."""
import cli
from test_contract import check_records


if __name__ == "__main__":
    check_records()
    print("[PASS] offline mooring comparison")
    data = cli.run([])
    if "error" in data:
        code = data["error"]["code"]
        print("[SKIP]" if code in (4, 5) else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if code in (4, 5) else code)
    print("[PASS]", data["meta"]["directory_total"], "paired records,",
          sum(r["depths_differ"] for r in data["results"]), "depth discrepancies")
