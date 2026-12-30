#!/usr/bin/env python3
"""Check the trimmed directory and out-of-order sitemap offline."""
from datetime import datetime, timezone
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
HTML = (FIX / "directory.html").read_text(encoding="utf-8")
XML = (FIX / "properties.xml").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)


def check():
    rows, skipped = cli.directory(HTML)
    assert not skipped and not cli.add_dates(rows, XML, NOW)
    unit, room = rows
    assert unit["bedrooms"] == 2 and unit["advertised"] == "$500"
    assert unit["page_modified"] == "2026-12-22T13:00:00+00:00"
    assert room["title"] == "Example – Room" and room["bathrooms"] == 3
    assert room["reference"] == "BAZ901" and room["rent_period"] is None


if __name__ == "__main__":
    check()
    print("[PASS] fixture directory, prices, room counts and sitemap")
    data = cli.lookup([])
    error = data.get("error", {})
    if error.get("code") in (4, 5):
        print("[SKIP] live network error", error["message"])
    else:
        assert not error, error
        meta = data["meta"]
        assert meta["returned"] == len(data["results"])
        assert meta["returned"] + meta["skipped_count"] == meta["total"]
        for row in data["results"]:
            assert cli.matches(row, cli.plain(row["reference"].replace("BAZ", "BAZ–")))
        print("[PASS] live directory totals and reference matching", meta["returned"])
