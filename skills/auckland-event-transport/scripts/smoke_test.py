#!/usr/bin/env python3
"""One AT event index read."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture event tickets and dates")
    data = cli.run(["--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    rows = data["results"]
    if len(rows) != data["meta"]["listed"] or not any(r["travel_notice"] for r in rows):
        print("[FAIL] live event cards or notices missing")
        return 1
    print("[PASS] live event index", len(rows), data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
