#!/usr/bin/env python3
"""Fixture checks, then one live group of programmes."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture rounds, places, amounts and dates")
    data = cli.run(["rounds", "student-teachers"])
    if "error" in data:
        skipped = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live scholarships:", data["error"]["message"])
        return 0 if skipped else 1
    rounds = [r for row in data["results"] for r in row["rounds"]]
    if not any("Allowance" in r["facts"] for r in rounds):
        print("[FAIL] live scholarships show no allowance")
        return 1
    print("[PASS] live scholarships:", data["meta"]["returned"], "of", data["meta"]["listed"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
