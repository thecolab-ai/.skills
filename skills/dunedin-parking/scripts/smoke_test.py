#!/usr/bin/env python3
"""Check both trimmed parking groups and the live lots page."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/parking.html").read_text(encoding="utf-8")
COUNTS = {"buildings": (1, 1), "lots": (1, 2)}
DAY = date(2024, 12, 31)


def check_fixture():
    with patch.object(cli, "EXPECTED", COUNTS):
        buildings, notes, updated, period = cli.parse(SAMPLE, "buildings", DAY)
        lots, *_ = cli.parse(SAMPLE, "lots", DAY)
    assert buildings[1]["fields"]["Sunday"] is None and len(notes) == 4
    assert updated == "2024-11-30" and period == "2024/25"
    assert lots[1]["fields"]["Sunday"] == "Free" and lots[2]["fields"]["Saturday 9am and 6pm"] == "$4.00"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: holidays, fee labels, blanks and free parking")
    try:
        data = cli.lookup("lots")
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        assert data["meta"]["total"] == len(data["results"]) == 13
        assert data["meta"]["paging_complete"]
        print("[PASS] live 13 lot rows", data["meta"]["latest_data"], data["meta"]["fee_year"])
