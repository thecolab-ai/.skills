#!/usr/bin/env python3
"""Check both schedules in one live response."""
from test_contract import check
import cli


def main():
    check()
    print("[PASS] offline card schedules")
    try:
        page = cli.nzfetch.fetch_text(cli.URL, timeout=15, max_bytes=500_000, allowed_hosts={"www.qcard.co.nz"})
    except cli.nzfetch.FetchError as exc:
        print("[SKIP]", exc)
        return 0
    for card in cli.CARDS:
        rows, skipped, missing = cli.parse(page, card)
        assert rows and not skipped and not missing, (skipped, missing)
        print("[PASS] live", card, len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
