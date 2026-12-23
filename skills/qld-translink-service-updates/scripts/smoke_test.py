#!/usr/bin/env python3
"""Check RSS format, then fetch one public bulletin."""
from datetime import datetime, timezone
from pathlib import Path

import cli

XML = (Path(__file__).resolve().parents[1] / "tests/fixtures/notices.xml").read_bytes()
NOW = datetime(2026, 12, 23, 9, tzinfo=timezone.utc)


def fixtures():
    date, rows = cli.parse_feed(XML, NOW)
    assert date == "2026-12-23T08:25:49+00:00" and len(rows) == 2
    assert rows[0]["services_shortened"] and rows[0]["warning"]
    assert rows[1]["title"] == "ⓘ Test & change" and rows[1]["region_text"] is None
    print("[PASS] fixture RSS dates, shortened services and categories")


if __name__ == "__main__":
    fixtures()
    try:
        feed, notices = cli.parse_feed(cli.nzfetch.fetch_bytes(cli.SOURCE_URL, timeout=10)[0],
                                       datetime.now(timezone.utc))
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
    else:
        assert feed and notices[0]["url"] and notices[0]["impact"]
        print(f"[PASS] live {len(notices)} notices at {feed}")
