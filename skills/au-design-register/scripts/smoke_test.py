#!/usr/bin/env python3
"""Check one Australian design application."""
import cli
from test_contract import fixtures, NUMBER


def main():
    fixtures()
    result = cli.run([NUMBER, "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    row, = result["results"]
    assert row["application_number"] == NUMBER and row["dates"]["filing"] == "2023-01-11"
    assert row["products"] and row["classifications"]
    print("[PASS] live design", NUMBER, row["status_date"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
