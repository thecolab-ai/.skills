#!/usr/bin/env python3
"""Check displayed copies and a live ISBN."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
ISBN = "9781760789022"
SEARCH = (ROOT / "tests/fixtures/search.html").read_text()
BOOK = (ROOT / "tests/fixtures/copies.html").read_text()


def fixture():
    url, count = cli.listing(SEARCH, ISBN)
    assert count == 1
    row = cli.book(BOOK, ISBN, url)
    assert [r["year"] for r in row["copies"]] == ["2016", "2020"]
    assert [r["price_aud"] for r in row["copies"]] == ["8.00", "8.00"]


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture copy years and prices")
    data = cli.lookup([ISBN])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        raise SystemExit(0 if skipped else 1)
    item, = data["results"]
    assert item["isbn13"] == ISBN and item["copies"]
    print("[PASS] live", item["title"], len(item["copies"]), "listed copies")
