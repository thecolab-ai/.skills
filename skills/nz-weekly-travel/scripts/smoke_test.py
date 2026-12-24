#!/usr/bin/env python3
"""Probe the latest published visitor total."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture totals, purpose, dates and series")
    out = cli.run(["visitors"])
    if "error" in out:
        error = out["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live Stats NZ", error["message"])
        return 0 if skipped else 1
    row, = out["results"]
    if row["week_ended"] != out["meta"]["latest_data"] or row["arrivals"] <= 0:
        print("[FAIL] live visitor total")
        return 1
    print("[PASS] live visitors", row["week_ended"], row["arrivals"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
