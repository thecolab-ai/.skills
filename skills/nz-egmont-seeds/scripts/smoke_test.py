#!/usr/bin/env python3
"""Check seed search and printed packet labels."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
PAGE = (FIX / "search.html").read_text(encoding="utf-8")
PRODUCT = (FIX / "product.html").read_text(encoding="utf-8")


def fixtures():
    rows, m, skipped = cli.search(PAGE, "pea", 1)
    assert m["total"] == 2 and not skipped and rows[0]["handle"] == "test-pea"
    (row,), _, skipped = cli.product(PRODUCT, rows[0]["url"])
    assert not skipped and row["size_labels"] == ["50 Seeds", "BULK 500g Pack"]
    assert row["growing_labels"]["Germination temperature"] == "6 to 24℃"


def main():
    fixtures()
    print("[PASS] fixture results, packet options and temperature")
    doc = cli.lookup(["product", "beans-broad-imperial-green"])
    if "error" in doc:
        error = doc["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    row, = doc["results"]
    assert row["growing_labels"] and row["size_labels"]
    print("[PASS] live packet labels", len(row["growing_labels"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
