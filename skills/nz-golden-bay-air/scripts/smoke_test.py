#!/usr/bin/env python3
"""Check route structures and the live airline page."""
from datetime import datetime
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/schedule.html").read_text()
NOW = datetime(2023, 10, 4)
ROUTE = "Karamea⇄Takaka"


def check_fixture():
    data = cli.parse_tab(SAMPLE, ROUTE, NOW.date())
    a, b = data["schedules"]
    assert a["rows"][1]["period"] == "1 May-31 May" and a["rows"][1]["depart"] == "2:00pm"
    assert b["direction"] == "Takaka→Karamea" and b["rows"][2]["depart"] is None
    assert data["fare_table"][2] == ["Takaka→Karamea", "$111pp", "$123pp"]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: split table, shared periods and directional fares")
    try:
        data = cli.lookup()
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        assert data["meta"]["total"] == len(data["results"]) == 4 and data["meta"]["paging_complete"]
        assert sum(len(row["schedules"]) for row in data["results"]) == 7
        print("[PASS] live 4 routes and 7 directions")
