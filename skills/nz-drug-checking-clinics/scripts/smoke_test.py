#!/usr/bin/env python3
"""Check dated session links offline and live."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/source-sample.json").read_text()
NOW = datetime(2026, 1, 4, tzinfo=timezone.utc)


def sample(*args, page=PAGE, now=NOW):
    value = json.loads(page) if isinstance(page, str) else page
    with patch.object(cli, "fetch_json", side_effect=[value]):
        return cli.lookup(args, now)


def fixtures():
    data = sample()
    assert data["meta"]["linked_dates"] == 3 and not data["meta"]["partial"]
    first, winter, event = data["results"]
    assert first["start"] == "2026-01-04T11:30:00+13:00"
    assert winter["start"] == "2026-06-02T10:00:00+12:00"
    assert event["end"] == "2027-01-02T19:00:00+13:00" and event["access"] == "Event"
    assert sample("--region", "one")["results"] == [first, winter]
    assert sample("--events")["results"] == [event]
    ended = sample(now=datetime(2026, 1, 4, 2, tzinfo=timezone.utc))
    assert ended["meta"]["ended"] == 1 and ended["results"] == [winter, event]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture dated sessions, filters, NZDT and NZST")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
        else:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
    else:
        m = data["meta"]
        assert m["returned"] == len(data["results"]) and m["paging_complete"]
        assert all(isinstance(row["providers"], list) for row in data["results"])
        print("[PASS] live verified dated sessions", m["returned"], "skipped", m["skipped_count"])
