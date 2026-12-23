#!/usr/bin/env python3
"""Check council sensor joins, missing readings and the live window."""
import json
from datetime import datetime, timezone
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/gauges.json").read_text())
NOW = datetime(2026, 12, 23, 11, tzinfo=timezone.utc)


def fixture_checks():
    stamps, rows = cli.parse_feed(**SAMPLE, now=NOW)
    by_id = {r["sensor_id"]: r for r in rows}
    assert len(stamps) == 12 and len(rows) == 4
    assert by_id["E2114"]["value"] == 0 and by_id["E2114"]["unit"] == "mm"
    assert by_id["E1764"]["value"] == 0.48 and by_id["E1764"]["unit"] == "m"
    assert by_id["E1588"]["measured"] == "2026-12-23T20:50:00+10:00"
    assert by_id["E1607"]["value"] is None and by_id["E1607"]["missing_reason"] == "sensor column absent"


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture sensor join, AEST, zero and unknown")
    try:
        meta, obs = cli.fetch(cli.SENSORS), cli.fetch(cli.SOURCE)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        stamps, rows = cli.parse_feed(meta, obs, datetime.now(timezone.utc))
        assert rows and len(stamps) == 12
        print("[PASS] live", len(rows), "sensors", stamps[0].isoformat())
