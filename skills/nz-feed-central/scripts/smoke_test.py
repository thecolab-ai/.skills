#!/usr/bin/env python3
"""Offline fixtures and one small live collection."""
import json
from pathlib import Path
import subprocess
import sys

import test_contract


def main():
    if not test_contract.passed():
        print("[FAIL] fixture parser tests")
        return 1
    print("[PASS] fixture parser tests")
    cmd = [sys.executable, str(Path(__file__).with_name("cli.py")), "hay-chaff", "--json"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    data = json.loads(result.stdout)
    if result.returncode in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    if (result.returncode or data["meta"]["returned"] != len(data["results"])
            or data["results"] and not any(r["price_nzd"] and r["url"].startswith("https://feedcentral.co.nz/products/")
                       for r in data["results"])):
        print("[FAIL] live hay and chaff", data.get("error", "missing priced variants"))
        return 1
    print("[PASS] live hay and chaff prices")
    return 0


if __name__ == "__main__":
    sys.exit(main())
