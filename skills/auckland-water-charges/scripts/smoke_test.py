#!/usr/bin/env python3
"""Read the current residential charge sheet once."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture PDF streams, dates, charges and exceptions")
    data = cli.run(["--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    rows = data["results"]
    if not any(r.get("volume_rule") for r in rows) or not all(r["charge"] for r in rows):
        print("[FAIL] live residential charges or exceptions missing")
        return 1
    print("[PASS] live residential charges", data["meta"]["effective_from"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
