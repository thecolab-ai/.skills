#!/usr/bin/env python3
"""Check a trimmed page, then read both live port lists."""
from argparse import Namespace
from datetime import date
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/ferry.html").read_text(encoding="utf-8")


def check_fixture():
    rows, notes, check_in, bags = cli.parse(SAMPLE, date(2024, 10, 1))
    assert len(rows) == 6 and rows[0]["expired_as_printed"] and rows[0]["from_date"] is None
    assert not rows[2]["future_start"] and rows[2]["expired_as_printed"] is None
    assert rows[-1]["future_start"] and rows[-1]["port"] == "Oban"
    assert rows[-1]["departures"] == ["7:35am", "12:10pm"]
    assert rows[0]["terminal"] == "Example Terminal & Wharf."
    assert "Christmas Day" in notes[1] and "arrangement" in bags
    assert "45 minutes" in check_in and "15 minutes" in check_in and "25 minutes" not in check_in


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: periods, ports, holiday exceptions, ferry check-in")
    try:
        data = cli.lookup(Namespace(port=None))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        assert data["meta"]["total"] == len(data["results"]) == 6
        assert data["meta"]["partial"] and all(r["departures"] for r in data["results"])
        print("[PASS] live six departure lists, last From heading", data["meta"]["latest_data"])
