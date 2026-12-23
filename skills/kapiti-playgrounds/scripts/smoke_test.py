#!/usr/bin/env python3
"""One filtered live lookup after deterministic directory checks."""
import json
import subprocess
import sys
from pathlib import Path

from test_contract import checks


def main():
    checks()
    print("[PASS] fixture playground cards, local filters, paging and error handling")
    done = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), "find",
                           "--amenity", "Swing", "--limit", "1", "--json"],
                          capture_output=True, text=True, timeout=60)
    data = json.loads(done.stdout)
    if done.returncode:
        reason = data["error"]["message"]
        if done.returncode in (4, 5) and not any(code in reason for code in ("404", "410")):
            print(f"[SKIP] live query: {reason}")
            return 0
        print(f"[FAIL] live query: {reason}")
        return 1
    assert data["meta"]["total_matches"] > 1 and len(data["results"]) == 1
    assert "Swing" in data["results"][0]["amenities"] and data["results"][0]["address"]
    print("[PASS] live playgrounds with swings", data["meta"]["total_matches"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
