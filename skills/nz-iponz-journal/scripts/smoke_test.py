#!/usr/bin/env python3
"""Fixture checks plus one live look at IPONZ's Journal calendar."""
from datetime import date

import cli
from testkit import fixture, live


def check_fixture():
    issues, pdfs, cut_off, skipped = cli.parse(fixture("journal.html"), date(2026, 12, 30))
    by = {r["journal"]: r for r in issues}
    assert len(issues) == 11 and not skipped and len(pdfs) == 6 and "one day prior" in cut_off
    assert (by[1771]["publication_date"], by[1771]["registration_date"]) == ("2027-01-29", "2027-05-03")
    assert by[1771]["state"] == "scheduled" and by[1770]["state"] == "published" and by[1598]["state"] == "date passed"
    # IPONZ's own file name for this one is misspelt, so links are read and never built.
    assert by[1769]["document_url"].endswith("/1769-iponz-informaton.pdf")
    assert by[1676]["publication_date"] == "2019-02-22" and by[1676]["publication_text"] == "22 Febuary 2019"
    assert by[1683]["registration_date"] is None and "misprint" in by[1683]["registration_problem"]


def check_live(data):
    row, = data["results"]
    assert row["state"] == "scheduled" and row["publication_date"] > data["meta"]["today_nz"]
    assert row["registration_date"] > row["publication_date"] and row["journal"] >= 1771


def main():
    check_fixture()
    print("[PASS] fixture Journal calendar")
    return live(["next"], check_live)


if __name__ == "__main__":
    raise SystemExit(main())
