#!/usr/bin/env python3
"""Check a trimmed film panel then read today's programme."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/listings.html").read_text(encoding="utf-8")


def check_fixture():
    rows = cli.parse(SAMPLE, "today", date(2024, 12, 31))
    assert [r["start"] for r in rows] == ["09:30", "12:00"]
    assert rows[0]["classification"] == "PG" and rows[0]["title"] == "Example & Sample"
    assert rows[0]["rating_note"] == "Example note" and rows[0]["date"] == "2024-12-31"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: local dates, sessions and badges")
    try:
        try:
            data = cli.lookup("today")
        except ValueError as exc:
            # Late in the evening today's tab holds only a picture. Tomorrow's shows the page still reads.
            if "no dated programme" not in str(exc):
                raise
            data = cli.lookup("tomorrow")
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    except ValueError as exc:
        if "no dated programme" not in str(exc):
            raise
        print("[SKIP]", exc)
    else:
        assert data["meta"]["total"] == len(data["results"])
        assert all(r["date"] == data["meta"]["latest_data"] for r in data["results"])
        print("[PASS] live", data["meta"]["latest_data"], data["meta"]["total"], "sessions")
