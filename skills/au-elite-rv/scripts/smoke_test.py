#!/usr/bin/env python3
"""Validate the public used inventory without printing listings."""
import cli
from test_contract import fixtures


if __name__ == "__main__":
    fixtures()
    print("[PASS] offline cards, terms and errors")
    try:
        body = cli.fetch(cli.URL)
    except cli.nzfetch.FetchError as error:
        print("[SKIP] live", error)
    else:
        rows, skipped = cli.parse(body)
        assert rows and all(r["charge_terms"] and r["price_aud"] > 0 for r in rows)
        print("[PASS] live verified", len(rows), "skipped", len(skipped))
