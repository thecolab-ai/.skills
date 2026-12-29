#!/usr/bin/env python3
"""Probe the Board display without printing personal data."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture registration dates, scopes and APC visibility")
    out = cli.run(["--surname", "Wood"])
    if "error" in out:
        error = out["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live register", error["message"])
        return 0 if skipped else 1
    if not out["results"] or not all(r["scopes"] for r in out["results"]):
        print("[FAIL] live Board scopes")
        return 1
    print("[PASS] live Board", out["meta"]["total"], "matches")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
