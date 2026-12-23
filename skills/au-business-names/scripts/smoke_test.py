#!/usr/bin/env python3
"""Verify fixtures before a bounded live business name lookup."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    result = cli.run(["--abn", "88000014675", "--limit", "2", "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert result["meta"]["total"] >= len(result["results"]) > 0
    assert any(row["abn"] == "88000014675" and row["name_status"]
               for row in result["results"])
    print("[PASS] live ASIC name status, ABN and row count", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
