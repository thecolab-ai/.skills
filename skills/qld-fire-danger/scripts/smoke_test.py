#!/usr/bin/env python3
"""Check Queensland calendar days and one live statewide forecast."""
import json
from datetime import datetime, timezone
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/district.json").read_text())
NOW = datetime(2026, 1, 1, 4, tzinfo=timezone.utc)


def fixture_checks():
    rows = cli.parse_district(SAMPLE, NOW)
    assert rows[0]["date"] == "2026-01-02" and rows[2]["fire_danger"] == "No Rating"
    assert rows[0]["map_processed"] == "2026-01-01T13:00:00+10:00"
    assert rows[-1]["date"] == "2026-01-05" and rows[-1]["fire_danger"] == "Extreme"


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture AEST calendar dates and ratings")
    try:
        feed = cli.nzfetch.fetch_json(cli.SOURCE, timeout=10, allowed_hosts={"services1.arcgis.com"})
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        stamp, rows = cli.parse_feed(feed, datetime.now(timezone.utc))
        assert stamp and len(rows) == 56 and len({r["district"] for r in rows}) == 14
        print("[PASS] live", len(rows), "district days", stamp)
