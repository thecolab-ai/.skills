#!/usr/bin/env python3
"""Bounded public search, with parser checks even during outages."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture TAIC search, dates, status and report link")
    result = cli.run(["search", "Manahau"])
    if "error" in result:
        error = result["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live TAIC", error["message"])
        return 0 if skipped else 1
    if not any(r["number"] == "MO-2024-205" and r["incident_date"] == "2024-08-31"
               for r in result["results"]):
        print("[FAIL] live TAIC Manahau inquiry missing")
        return 1
    print("[PASS] live TAIC Manahau number and incident date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
