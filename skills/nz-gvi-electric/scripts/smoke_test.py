#!/usr/bin/env python3
"""Check fixtures plus the first page of live vehicle listings."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture vehicle labels, filters and paging")
    try:
        page = cli.nzfetch.fetch_text(cli.URL, allowed_hosts={cli.HOST}, timeout=12, max_bytes=2000000)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] live", exc)
        return
    last, total, rows, skipped = cli.parse(page, 1, 0)
    assert rows and len(rows) + len(skipped) == last <= total
    print("[PASS] live first page", len(rows), "of", total)


if __name__ == "__main__":
    main()
