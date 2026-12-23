#!/usr/bin/env python3
"""Verify one public edition and its trimmed offline example."""
from pathlib import Path
import cli

ISBN = "9780733344756"
URL = f"{cli.BASE}/sample/book/{ISBN}.html"
PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/edition.html").read_text(encoding="utf-8")


def fixtures():
    row = cli.parse_page(PAGE, ISBN, URL)
    assert row["price_aud"] == "27.99" and row["page_country"] == "NZ"
    assert row["publication_date"] == "2026-11-30" and row["format"] == "Hardcover"
    assert row["availability"] == "InStock"
    unknown = PAGE.replace('"availability":"https://schema.org/InStock",', '')
    assert cli.parse_page(unknown, ISBN, URL)["availability"] is None


def main():
    fixtures()
    print("[PASS] fixture edition, AUD amount and missing stock label")
    data = cli.lookup([ISBN])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row, = data["results"]
    assert row["isbn13"] == ISBN and row["format"] == "Hardcover"
    assert row["title"] and row["price_aud"] and data["meta"]["total"] == 1
    print("[PASS] live print edition", ISBN, row["price_aud"], "AUD")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
