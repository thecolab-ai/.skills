#!/usr/bin/env python3
"""Check listing fields and a small live query."""
from pathlib import Path
import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "source-sample.html").read_text()
BOOK = (FIXTURES / "book.html").read_text()


def check_fixture():
    rows, meta = cli.search(PAGE, "A & B", 1)
    assert meta["total"] == 2 and rows[0]["price_nzd"] == "49.99"
    assert rows[1]["author"] is None and rows[1]["availability"] == "On Order - In Store Soon"
    detail, = cli.book(BOOK, "11")[0]
    assert detail["isbn"] == "9780000000002"
    assert detail["availability"] == rows[0]["availability"] == "In Stock"


def main():
    check_fixture()
    print("[PASS] fixture")
    data = cli.lookup(["search", "tramping"])
    if "error" in data:
        code = data["error"]["code"]
        print("[SKIP]" if code in (4, 5) else "[FAIL]", data["error"]["message"])
        return 0 if code in (4, 5) else 1
    assert data["meta"]["returned"] == len(data["results"]) > 0
    print("[PASS] live tramping", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
