#!/usr/bin/env python3
"""Fixture checks, then one plan known to carry easements."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture plan with areas, a line and a shared number")
    data = cli.run(["plan", "DP 414898", "--json"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5) and "HTTP 404" not in error["message"]
        print("[SKIP]" if skipped else "[FAIL]", "live survey plan", error["message"])
        return 0 if skipped else 1
    if not any(r["type"] == "Easement" and r["calculated_area_m2"] for r in data["results"]):
        print("[FAIL] live DP 414898 has no easement with an area")
        return 1
    print("[PASS] live DP 414898,", data["meta"]["matched"], "records, newest title", data["meta"]["newest_title_in_service"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
