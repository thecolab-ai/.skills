#!/usr/bin/env python3
"""Check offline fixtures, then one small point intersection."""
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
    cmd = [sys.executable, str(Path(__file__).with_name("cli.py")), "--point", "174.8", "-36.26", "--json"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=55)
    data = json.loads(result.stdout)
    if result.returncode in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    if (result.returncode or not data["meta"]["complete"]
            or not any(r["napalis_id"] == 2797331 and "Cape Rodney" in r["name"] for r in data["results"])):
        print("[FAIL] live Cape Rodney point", data.get("error", "reserve not found"))
        return 1
    print("[PASS] live Cape Rodney point")
    return 0


if __name__ == "__main__":
    sys.exit(main())
