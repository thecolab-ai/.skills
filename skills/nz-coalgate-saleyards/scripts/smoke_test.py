#!/usr/bin/env python3
"""Offline fixtures and the live sheep report."""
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
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=70)
    data = json.loads(result.stdout)
    if result.returncode in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    if (result.returncode or data["meta"]["total"] != len(data["results"])
            or not data["results"]
            or len(data["results"]) + data["meta"]["skipped_count"] != (6 if data["meta"].get("not_offered") else 9)):
        print("[FAIL] live sheep sale", data.get("error", "missing prices"))
        return 1
    print("[PASS] live sheep sale prices", len(data["results"]), "readable,", data["meta"]["skipped_count"], "skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
