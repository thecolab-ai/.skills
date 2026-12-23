#!/usr/bin/env python3
"""Offline fixtures first, then one live workbook download."""
import json
import subprocess
import sys
from pathlib import Path

from test_contract import checks


def main():
    checks()
    print("[PASS] fixture registration totals, snapshot dates, invalid inputs and source failures")
    done = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), "counts", "--json"],
                          capture_output=True, text=True, timeout=90)
    result = json.loads(done.stdout)
    if done.returncode:
        message = result["error"]["message"]
        if done.returncode in (4, 5) and not any(code in message for code in ("404", "410")):
            print(f"[SKIP] live workbook: {message}")
            return 0
        print(f"[FAIL] live workbook: {message}")
        return 1
    assert len(result["results"]) == 68 and result["meta"]["latest_data"]
    national = next(row for row in result["results"] if row["council"] == "New Zealand")
    assert national["registered"] > 0
    print("[PASS] live 67 council areas and national total", result["meta"]["latest_data"], national["registered"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
