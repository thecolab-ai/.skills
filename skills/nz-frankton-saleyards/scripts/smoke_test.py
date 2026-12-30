#!/usr/bin/env python3
"""Offline fixtures and the live Frankton combined report."""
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
    cmd = [sys.executable, str(Path(__file__).with_name("cli.py")), "--json"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=85)
    data = json.loads(result.stdout)
    if result.returncode in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    if (result.returncode or data["meta"]["total"] != len(data["results"]) + data["meta"]["skipped_count"]
            or not data["results"]):
        print("[FAIL] live Frankton combined report", data.get("error", "missing stock lines"))
        return 1
    print("[PASS] live Frankton combined report", data["meta"]["skipped_count"], "skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
