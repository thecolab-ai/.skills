#!/usr/bin/env python3
"""Probe the WorkSafe court index."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture fine wording, status and last page")
    data = cli.run(["court", "2024"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live WorkSafe", error["message"])
        return 0 if skipped else 1
    if not data["results"] or not all("fine_text" in row for row in data["results"]):
        print("[FAIL] live court fields")
        return 1
    print("[PASS] live WorkSafe", data["meta"]["returned"], "of", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
