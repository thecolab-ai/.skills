#!/usr/bin/env python3
"""Offline fixtures and the live Ecrotek product page."""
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
    cmd = [sys.executable, str(Path(__file__).with_name("cli.py")), "products", "hiveware-frames", "--json"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=70)
    data = json.loads(result.stdout)
    if result.returncode in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    if (result.returncode or data["meta"]["page_count"] != len(data["results"]) + data["meta"]["skipped_count"]
            or (not data["results"] and "No products listed" not in data["meta"]["scope"])):
        print("[FAIL] live Ecrotek product page", data.get("error", "missing products"))
        return 1
    print("[PASS] live Ecrotek product page")
    return 0


if __name__ == "__main__":
    sys.exit(main())
