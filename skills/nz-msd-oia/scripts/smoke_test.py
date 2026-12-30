#!/usr/bin/env python3
"""Verify one public archive month."""
import cli
from test_contract import archive_variants, fixtures, malformed_date


def main():
    fixtures()
    malformed_date()
    archive_variants()
    print("[PASS] fixture MSD index and paired PDF and Excel links")
    result = cli.run(["--month", "2026-07", "--title", "bond grants"])
    if "error" in result:
        error = result["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", "live archive", error["message"])
        return 0 if skipped else 1
    if {r["format"] for r in result["results"] if r["release_date"] == "2026-07-01"} != {"pdf", "xlsx"}:
        print("[FAIL] live MSD bond grant release links")
        return 1
    print("[PASS] live MSD bond grant release and spreadsheet")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
