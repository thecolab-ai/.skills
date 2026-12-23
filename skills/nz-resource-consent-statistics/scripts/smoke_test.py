#!/usr/bin/env python3
"""Check offline fixtures before downloading one annual workbook."""
import json
import subprocess
import sys
from pathlib import Path

from test_contract import checks


def main():
    checks()
    print("[PASS] fixture yearly records, missing values and source failures")
    done = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), "--council",
                           "Auckland", "--json"], capture_output=True, text=True, timeout=110)
    data = json.loads(done.stdout)
    if done.returncode:
        reason = data["error"]["message"]
        if done.returncode in (4, 5) and not any(code in reason for code in ("404", "410")):
            print(f"[SKIP] live query: {reason}")
            return 0
        print(f"[FAIL] live query: {reason}")
        return 1
    row, = data["results"]
    assert row["council"] == "Auckland" and sum(row["decision"].values()) == row["records"] > 0
    assert data["meta"]["latest_data"] and data["meta"]["source_records"] > row["records"]
    print("[PASS] live Auckland records", row["records"], data["meta"]["period_nz"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
