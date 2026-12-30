#!/usr/bin/env python3
"""Check one NT company registration through both public pages."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    data = cli.run(["--registration", "190720ZU", "--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", "live", error["message"])
        return 0 if skip else 1
    row, = data["results"]
    assert row["registration"] == "190720ZU" and row["active_periods"]
    print("[PASS] live NT registration", row["registration"], len(row["active_periods"]), "periods")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
