#!/usr/bin/env python3
"""Read the public information page without visiting a booking provider."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture sessions, price groups and conditions")
    result = cli.run(["--json"])
    if "error" in result:
        error = result["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    rows = result["results"]
    if {r["group"] for r in rows if r["prices"]} != set(cli.GROUPS):
        print("[FAIL] live admission groups")
        return 1
    print("[PASS] live admission groups", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
