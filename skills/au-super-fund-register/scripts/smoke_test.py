#!/usr/bin/env python3
"""Verify one public offer fund and linked product records."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    result = cli.run(["--registration", "R1001693"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    row, = result["results"]
    assert row["registration"] == "R1001693" and row["mysuper_products"]
    print("[PASS] live APRA", result["meta"]["source_funds"], result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
