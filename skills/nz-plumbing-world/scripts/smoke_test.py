#!/usr/bin/env python3
"""Check branch names and separate trade hours."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
INDEX = (ROOT / "stores.html").read_text(encoding="utf-8")
DETAIL = (ROOT / "branch.html").read_text(encoding="utf-8")


def check_fixture():
    with patch.object(cli, "EXPECTED", (1, 2)):
        one, two = cli.directory(INDEX)
    assert two["slug"] == "test" and "Trade Branch" in two["branch"]
    row = cli.detail(DETAIL, one)
    assert "9am" in row["opening_hours"] and "7am" in row["trade_hours"]
    assert row["address"] == "12 Sample Street, District, Northland, 0123, New Zealand"


def main():
    check_fixture()
    print("[PASS] fixture region, address and hours")
    result = cli.lookup(["--branch", "hamilton"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    row, = result["results"]
    assert "Hamilton" in row["branch"] and row["trade_hours"]
    print("[PASS] live Hamilton of", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
