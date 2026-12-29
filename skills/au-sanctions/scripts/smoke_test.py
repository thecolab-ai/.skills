#!/usr/bin/env python3
"""Confirm that a broad entity name lookup returns DFAT rows."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    data = cli.run(["--name", "bank", "--limit", "2", "--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", "live", error["message"])
        return 0 if skip else 1
    assert data["results"] and all("bank" in r["name"].casefold() for r in data["results"])
    print("[PASS] live DFAT workbook", data["meta"]["source_rows"], "name rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
