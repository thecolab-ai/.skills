#!/usr/bin/env python3
"""Probe the public Pharmacy Council list without printing personal data."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture registration detail and multiple hits")
    out = cli.run(["--name", "Stone"])
    if "error" in out:
        error = out["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live register", error["message"])
        return 0 if skipped else 1
    if not out["results"] or not all(r["number"].isdigit() for r in out["results"]):
        print("[FAIL] live Pharmacy Council search")
        return 1
    print("[PASS] live Pharmacy Council", out["meta"]["returned"], "displayed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
