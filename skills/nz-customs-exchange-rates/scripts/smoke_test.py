#!/usr/bin/env python3
"""Run the fixture first, then one public Customs request."""
import json
import subprocess
import sys
from pathlib import Path

from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture rates, dates, source integrity and failures")
    proc = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")),
                           "rates", "--json"], capture_output=True, text=True, timeout=35)
    data = json.loads(proc.stdout)
    if proc.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert proc.returncode == 0, data.get("error")
    rows = data["results"]
    assert data["meta"]["published"] == len(rows) >= 6
    current = {row["code"] for row in rows if row["current"]}
    assert {"USD", "AUD", "JPY"} <= current and len(current) * 2 == len(rows)
    print(f"[PASS] live Customs table has {len(current)} currencies in both periods")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
