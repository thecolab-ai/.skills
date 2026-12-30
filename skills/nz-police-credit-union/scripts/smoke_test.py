#!/usr/bin/env python3
"""Check all Police Credit Union sections and linked conditions once."""
import cli
from test_contract import check


def main():
    check()
    print("[PASS] offline rates, conditions and errors")
    try:
        page = cli.fetch(cli.URL)
        for product in cli.PRODUCTS:
            rows, skipped, notes = cli.parse(page, product)
            if product in cli.DETAIL:
                notes.extend(cli.details(cli.fetch(cli.DETAIL[product]), product))
            assert not skipped and all(r["rate_text"] and r["product"] for r in rows)
            print("[PASS] live", product, len(rows), "rates", len(notes), "conditions")
    except cli.nzfetch.FetchError as exc:
        print("[SKIP]", exc)


if __name__ == "__main__":
    main()
