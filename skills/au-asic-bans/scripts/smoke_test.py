#!/usr/bin/env python3
"""Check a dated historical record against the organisations file."""
import cli
from test_contract import fixtures, ACN


def main():
    fixtures()
    result = cli.run(ACN)
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert result["meta"]["total"] == len(result["results"]) > 0
    assert any(r["acn"] == "081402379" and r["end_as_listed"] == "2008-11-07" for r in result["results"])
    print("[PASS] live ASIC historical organisation record", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
