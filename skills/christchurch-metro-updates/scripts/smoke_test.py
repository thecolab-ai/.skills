#!/usr/bin/env python3
"""Verify the board structure offline, then read the live board once."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "updates.html"


def check_fixture():
    rows = cli.parse_board(SAMPLE.read_text(), date(2026, 5, 11))
    assert len(rows) == 2
    first, second = rows
    assert first["route"] == "Or" and first["end_date_passed"]
    assert first["starts"] == "2026-05-04" and first["ends"] == "2026-05-10"
    assert first["details"] == "From 4th May. See map."
    assert first["links"] == ["https://www.metroinfo.co.nz/test.png"]
    assert second["starts"] is None and second["ends"] == "Until further notice"
    assert second["details"] == "Details & dates" and second["kind"] == "Service change"


def main():
    check_fixture()
    print("[PASS] fixture: Metro dates, map, text and unknown start")
    try:
        board = cli.run(["updates"])
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
        return
    meta, rows = board["meta"], board["results"]
    assert meta["complete"] and meta["matched"] == meta["board_total"] == len(rows) > 0
    assert set(meta["route_codes"]) == {row["route"] for row in rows}
    assert all(row["details"] and row["source_url"].startswith(cli.URL) for row in rows)
    print(f"[PASS] live: {len(rows)} notices for {len(meta['route_codes'])} route groups")


if __name__ == "__main__":
    main()
