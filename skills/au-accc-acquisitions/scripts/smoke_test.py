#!/usr/bin/env python3
"""Verify fixtures before a bounded live acquisition lookup."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    result = cli.run(["--case", "MN-35064", "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert result["meta"]["total"] == len(result["results"]) > 0
    assert any(row["case_number"] == "MN-35064" and row["date"] == "2026-12-22"
               for row in result["results"])
    print("[PASS] live ACCC notification date, case number and row count", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
