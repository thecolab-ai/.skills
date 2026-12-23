#!/usr/bin/env python3
"""Exercise GA event parsing then one live layer request."""
import json
from datetime import datetime, timezone
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/events.json").read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 23, 10, 48, tzinfo=timezone.utc)


def fixture_checks():
    newest, older = cli.parse(SAMPLE, NOW)
    assert newest["event_id"] == "ga2026zhgzpr" and newest["magnitude"] == 2.6
    assert newest["origin_time"] == "2026-12-22T20:36:11.473Z"
    assert older["event_id"] == "ga2026zfrvmv" and older["magnitude_type"] == "MLa075"
    assert older["longitude"] == 123.95742798 and round(older["depth_km"], 2) == 10.99


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture UTC origin, magnitude scale, longitude and depth")
    try:
        feed = cli.nzfetch.fetch_json(cli.SOURCE, timeout=10, max_bytes=2000000,
                                      allowed_hosts={"earthquakes.ga.gov.au"})
    except cli.nzfetch.UnexpectedReply:
        raise
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        rows = cli.parse(feed, datetime.now(timezone.utc))
        assert rows and len(rows) == feed["numberMatched"]
        print("[PASS] live", len(rows), "events", feed["timeStamp"])
