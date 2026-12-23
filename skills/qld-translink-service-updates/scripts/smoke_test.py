#!/usr/bin/env python3
"""Check RSS format, then fetch one public bulletin."""
from datetime import datetime, timezone
from pathlib import Path

import cli

XML = (Path(__file__).resolve().parents[1] / "tests/fixtures/notices.xml").read_bytes()
NOW = datetime(2026, 12, 23, 9, tzinfo=timezone.utc)


def fixtures():
    rows = cli.parse_feed(XML, NOW)
    assert len(rows) == 2
    assert rows[0]["services_shortened"] and rows[0]["warning"]
    assert rows[1]["title"] == "ⓘ Test & change" and rows[1]["region_text"] is None
    print("[PASS] fixture RSS dates, shortened services and categories")


if __name__ == "__main__":
    fixtures()
    try:
        xml = cli.nzfetch.fetch_bytes(cli.SOURCE_URL, timeout=10)[0]
        notices = cli.parse_feed(xml, datetime.now(timezone.utc))
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    else:
        assert notices[0]["url"] and notices[0]["impact"]
        print(f"[PASS] live {len(notices)} notices")
