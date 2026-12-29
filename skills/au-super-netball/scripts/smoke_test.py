#!/usr/bin/env python3
"""Check offline cases and a known historical season."""
from test_contract import fixture
import cli

if __name__ == "__main__":
    fixture()
    print("[PASS] synthetic fixtures")
    try:
        page = cli.nzfetch.fetch_text(cli.VIEW.format(2025), timeout=15, max_bytes=1000000)
        games, skipped = cli.parse(page, 2025, cli.ZoneInfo("Australia/Sydney"))
        assert len(games) == 60 and not skipped
        print("[PASS] 2025 season", len(games))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", type(exc).__name__)
