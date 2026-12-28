#!/usr/bin/env python3
"""Verify the latest published month of ASIC company counts."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    result = cli.run([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert len(result["results"]) == 20 and result["meta"]["all_industries_companies"] > 0
    print("[PASS] live ASIC", result["meta"]["latest_data"], result["meta"]["all_industries_companies"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
