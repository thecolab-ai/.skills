#!/usr/bin/env python3
"""Check the index and one Massey overview."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
MAP = (FIXTURES / "index.xml").read_text()
SAMPLE = (FIXTURES / "source-sample.html").read_text()


def check_fixture():
    entries, skipped = cli.index(MAP)
    assert not skipped and len(entries) == 2 and entries[1]["slug"] == "māori-grant"
    with patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24, tzinfo=cli.nztime.NZ)):
        row, warnings = cli.overview(SAMPLE, entries[0])
    assert not warnings and row["overview"]["Value"] == "Up to $123 plus fees"
    assert row["opens"] == "2027-01-01" and row["closes"] == "2027-03-01"
    assert row["introductory_notes"] == ["Under review."]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture")
    try:
        entries, skipped = cli.index(cli.nzfetch.fetch_text(cli.MAP, **cli.HTTP))
        print("[PASS] indexed", len(entries), "warnings", len(skipped))
        entry = entries[0]
        award, warnings = cli.overview(cli.nzfetch.fetch_text(entry["source_url"], **cli.HTTP), entry)
        assert award["overview"]["Status"]
        print("[PASS] overview", entry["slug"], warnings)
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
