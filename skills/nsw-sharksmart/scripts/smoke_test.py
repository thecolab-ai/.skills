#!/usr/bin/env python3
"""Check a trimmed receiver and the live one-day layer."""
import json
from datetime import datetime, timezone
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/receiver.json").read_text())
NOW = datetime(2026, 12, 23, 11, tzinfo=timezone.utc)


def expand():
    empty = [dict(SAMPLE, properties=dict(SAMPLE["properties"], id=i, beachName=f"Test {i}",
                                         _notifications=[])) for i in range(39)]
    return dict(type="FeatureCollection", crs={"properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
                features=[SAMPLE, *empty])


def fixture_checks():
    row, = cli.parse_feed(expand(), NOW)
    assert row["beach"] == "Sharpes Beach" and row["receiver_id"] == 198
    assert row["detected_local"] == "2026-12-23T16:27:21.112000+11:00"


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture receiver, empty arrays and Sydney time")
    try:
        feed = cli.nzfetch.fetch_json(cli.SOURCE, timeout=12, allowed_hosts={"map-v2.pivotanalytics.com.au"},
                                      max_bytes=3000000)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        rows = cli.parse_feed(feed, datetime.now(timezone.utc))
        assert rows and rows[0]["message"]
        print("[PASS] live messages", len(rows), rows[0]["detected_utc"])
