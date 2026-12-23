#!/usr/bin/env python3
"""Run the fixture checks and verify one complete live feed."""
import json
import subprocess
import sys
from pathlib import Path

from test_contract import checks


def main():
    checks()
    print("[PASS] fixture feed, filters, date boundaries and incomplete responses")
    done = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), "find", "--json"],
                          capture_output=True, text=True, timeout=70)
    data = json.loads(done.stdout)
    if done.returncode:
        reason = data["error"]["message"]
        if done.returncode in (4, 5) and not any(code in reason for code in ("404", "410")):
            print(f"[SKIP] live query: {reason}")
            return 0
        print(f"[FAIL] live query: {reason}")
        return 1
    assert len(data["results"]) == data["meta"]["board_total"] > 0
    assert all(r["closing_date"] and r["title"] and r["url"] for r in data["results"])
    print("[PASS] live board count matches RSS", data["meta"]["board_total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
