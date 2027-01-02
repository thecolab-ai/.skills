#!/usr/bin/env python3
"""Fixture checks, then the newest live records."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture species, date and counts")
    data = cli.run(["counts", "--species", "Prosthemadera novaeseelandiae", "--year", "2026", "--limit", "5"])
    if "error" in data:
        skipped = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live records:", data["error"]["message"])
        return 0 if skipped else 1
    if not data["results"] or not any(r["heard"] or r["seen"] for r in data["results"]):
        print("[FAIL] live records have no birds heard or seen")
        return 1
    print("[PASS] live records:", data["meta"]["matching"], "of tūī in 2026, newest", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
