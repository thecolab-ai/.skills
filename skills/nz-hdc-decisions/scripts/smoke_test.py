#!/usr/bin/env python3
"""Probe the HDC index once."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture filters, listed date and pager")
    data = cli.run(["2026", "--provider", "Medical Centre"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live HDC", error["message"])
        return 0 if skipped else 1
    if not data["results"] or not all("Medical Centre" in row["providers"] for row in data["results"]):
        print("[FAIL] live provider tags")
        return 1
    print("[PASS] live HDC", data["meta"]["returned"], "medical centre listings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
