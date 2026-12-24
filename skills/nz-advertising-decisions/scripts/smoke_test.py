#!/usr/bin/env python3
"""One public ASA page plus offline parser checks."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture combined outcomes and unknown appeal fields")
    result = cli.run(["--json"])
    if "error" in result:
        error = result["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live ASA search", error["message"])
        return 0 if skipped else 1
    rows = result["results"]
    if not rows or not any(row["outcome"] and row["date"] for row in rows):
        print("[FAIL] live ASA labelled dates and outcomes")
        return 1
    print("[PASS] live ASA listings", len(rows), "of", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
