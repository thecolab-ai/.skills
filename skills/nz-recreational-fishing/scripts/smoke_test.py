#!/usr/bin/env python3
"""Run the fixture suite, then one bounded MPI request."""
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
    cmd = [sys.executable, str(Path(__file__).with_name("cli.py")), "auckland-kermadec", "--species", "snapper", "--json"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=55)
    data = json.loads(result.stdout)
    if result.returncode in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    if (result.returncode or not data["meta"]["table_notes"] or
            not any("SNA1" in r["cells"]["Finfish species"] for r in data["results"])):
        print("[FAIL] live snapper rules", data.get("error", "missing SNA1 or footnote"))
        return 1
    print("[PASS] live snapper table and notes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
