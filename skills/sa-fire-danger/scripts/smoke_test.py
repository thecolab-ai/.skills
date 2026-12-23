#!/usr/bin/env python3
"""Check CFS periods and one current statewide forecast."""
from datetime import datetime, timezone
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/district.xml").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 23, 10, tzinfo=timezone.utc)


def fixture_checks():
    periods = cli.ET.fromstring(SAMPLE).findall(".//forecast-period")
    first, second = [cli.parse_period(p, cli.ZoneInfo(cli.ZONE)) for p in periods]
    assert first["fire_behaviour_index"] == 13 and first["fire_danger"] == "Moderate"
    assert first["date"] == "2026-12-23" and first["total_fire_ban"] is False
    assert second["fire_danger"] == "No Rating" and second["start"] == first["end"]


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture local periods, ban, rating and index")
    try:
        feed = cli.nzfetch.fetch_text(cli.SOURCE, timeout=10, allowed_hosts={"data.eso.sa.gov.au"})
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        stamp, rows = cli.parse_feed(feed, datetime.now(timezone.utc))
        assert stamp and len(rows) in (60, 75) and len({r["district"] for r in rows}) == 15
        print("[PASS] live", len(rows), "district days", stamp)
