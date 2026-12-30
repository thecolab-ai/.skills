#!/usr/bin/env python3
"""Check dates across daylight saving and the live calendar."""
from datetime import datetime
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/events.html").read_text()
NOW = datetime(2027, 4, 1)


def check_fixture():
    first, second = cli.parse(SAMPLE, NOW.date())
    assert first["show"] == "Test & Sample" and first["listed_end_time"] == "19:30"
    assert first["past_date"] and first["start"].endswith("+13:00")
    assert not second["past_date"] and second["start"].endswith("+12:00")
    assert second["listed_end_time"] is None


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture times and dates")
    try:
        data = cli.lookup()
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        assert data["meta"]["total"] == len(data["results"]) and data["meta"]["paging_complete"]
        print("[PASS] live", len(data["results"]), "Civic listings")
