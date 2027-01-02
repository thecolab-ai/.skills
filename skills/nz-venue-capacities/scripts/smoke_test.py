#!/usr/bin/env python3
"""Fixture checks plus one live search."""
import cli
from testkit import fixture, live


def check_fixture():
    venues, skipped = cli.parse(fixture("capacities.html"))
    by = {v["name"]: v for v in venues}
    assert len(venues) == 10 and not skipped
    assert [by["The Finery"][k] for k in (*cli.LAYOUTS, "spaces")] == [200, 130, 120, 50, 5]
    assert by["One New Zealand Stadium"]["cocktail"] == 36000  # printed 36,000
    beach = by["Ahu Ahu Beach Villas"]
    assert beach["theatre"] is None and beach["printed_as_zero"] == ["theatre", "meeting"] and beach["dining"] == 80
    assert by["Fantail & Turtle"]["url"] == "https://nzvenues.co.nz/auckland-venue/fantail-and-turtle"
    assert cli.page_dates(fixture("sitemap.xml"))[by["Awapuni Function Centre"]["url"]].startswith("2026-08-19T")


def check_live(data):
    assert data["meta"]["venues_read"] > 200 and data["results"]
    for row in data["results"]:
        assert row["location"] == "Wellington" and 100 <= row["dining"] < 100_000 and row["url"].startswith("https://nzvenues.co.nz/")


def main():
    check_fixture()
    print("[PASS] fixture capacity table")
    return live(["search", "--location", "wellington", "--min-dining", "100"], check_live)


if __name__ == "__main__":
    raise SystemExit(main())
