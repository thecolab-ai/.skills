#!/usr/bin/env python3
"""Check the venue reader and latest DIA export."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture totals, zero count and second page")
    data = cli.run(["--limit", "1"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live DIA", error["message"])
        return 0 if skipped else 1
    info = data["meta"]
    if info["returned"] != 1 or info["total"] != info["workbook_venues"]:
        print("[FAIL] live venue totals")
        return 1
    print("[PASS] live DIA", info["latest_data"], info["total"], "venues", info["machines_in_matches"], "machines")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
