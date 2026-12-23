#!/usr/bin/env python3
"""Check Hobart calendar days and one live statewide forecast."""
import json
from datetime import datetime, timezone
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/periods.json").read_text())
NOW = datetime(2026, 10, 3, 10, tzinfo=timezone.utc)


def fixture_checks():
    first, second = [cli.parse_period(p, cli.ZoneInfo(cli.ZONE)) for p in SAMPLE]
    assert first["fire_behaviour_index"] == 9 and first["fire_danger"] == "No Rating"
    assert first["start"] == "2026-10-04T00:00:00+10:00"
    assert second["start"] == first["end"] == "2026-10-05T00:00:00+11:00"


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture daylight saving, rating and index")
    try:
        feed = cli.nzfetch.fetch_text(cli.SOURCE, timeout=15, allowed_hosts={"www.fire.tas.gov.au"})
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        stamp, rows = cli.parse_feed(feed, datetime.now(timezone.utc))
        assert stamp and len(rows) == 44 and len({r["district"] for r in rows}) == 11
        print("[PASS] live", len(rows), "district days", stamp)
