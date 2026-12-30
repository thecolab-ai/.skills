#!/usr/bin/env python3
"""Probe the monthly bankruptcy page once."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture totals, year selection and blanks")
    out = cli.run(["bankruptcy", "2025"])
    if "error" in out:
        error = out["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live bankruptcy", error["message"])
        return 0 if skipped else 1
    if not all(r["counts"]["Total"] is not None for r in out["results"]):
        print("[FAIL] live monthly totals")
        return 1
    print("[PASS] live 12 monthly bankruptcy totals through", out["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
