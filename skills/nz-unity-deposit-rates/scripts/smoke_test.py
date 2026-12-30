#!/usr/bin/env python3
"""Check deposit fixtures and both views of the public rates page."""
import cli
from test_contract import check


def main():
    check()
    print("[PASS] offline rates, conditions and errors")
    try:
        page = cli.fetch_page()
    except cli.nzfetch.FetchError as exc:
        print("[SKIP]", exc)
        return
    for product in cli.PRODUCTS:
        rows, skipped = cli.parse(page, product)
        assert not skipped and all(r["rate_pct_pa"] and r["conditions"] for r in rows)
        print("[PASS] live", product, len(rows), "rates")


if __name__ == "__main__":
    main()
