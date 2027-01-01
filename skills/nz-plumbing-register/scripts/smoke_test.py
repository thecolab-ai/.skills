#!/usr/bin/env python3
"""Exercise PGDB without logging practitioner details."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture registration, licence, supervision and expiry")
    result = cli.run(["--name", "Brook", "--json"])
    if "error" in result:
        error = result["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live register", error["message"])
        return 0 if skipped else 1
    if not any(r["licences"] for r in result["results"]):
        print("[FAIL] live PGDB search returned no licence entries")
        return 1
    print("[PASS] live PGDB search", result["meta"]["returned"], "of", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
