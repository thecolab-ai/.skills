#!/usr/bin/env python3
"""Fixture checks plus one live search of IPONZ's notified exhibitions."""
import cli
from testkit import fixture, live


def check_fixture():
    rows, skipped = cli.parse(fixture("exhibitions.html"))
    assert len(rows) == 13 and not skipped
    assert rows[0] == {
        "event": "South Island Agricultural Field Days", "location": "1191 Courtenay Road, Kirwee",
        "event_dates": "8 March 2027 to 3 May 2027", "journal": 1769,
        "publication_date": "2026-11-27", "publication_text": "27 November 2026"}
    assert cli.read_date("27-Jun-25") == "2025-06-27" and cli.read_date("31 October 25") == "2025-10-31"
    assert cli.event_years("16 November 2001 \u2013 16 January 2002") == {2001, 2002}
    assert cli.event_years("26-Oct-18") == {2018} and cli.event_years("10-11 August 205") == set()


def check_live(data):
    assert data["meta"]["listed"] >= 700 and data["meta"]["latest_data"] >= "2026-11-27"
    assert any(r["event"] == "Fieldays 2027" and r["journal"] == 1766 for r in data["results"])


def main():
    check_fixture()
    print("[PASS] fixture notified exhibitions")
    return live(["search", "fieldays"], check_live)


if __name__ == "__main__":
    raise SystemExit(main())
