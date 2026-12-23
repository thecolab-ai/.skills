#!/usr/bin/env python3
"""Check routing details against a trimmed table and the live summer page."""
from argparse import Namespace
from datetime import date
from pathlib import Path

import cli

TEMPLATE = (Path(__file__).resolve().parents[1] / "tests/fixtures/table.html").read_text(encoding="utf-8")


def sample():
    page = ("<html>Great Walks season from 1st November 2025 to 2nd May 2026. "
            "Summer Timetable (1st November 2025 to 2nd May 2026)")
    for name, count in cli.TABLES.items():
        heading = "Kepler Shuttle Services" if name == "Kepler" else name + " To:"
        table = TEMPLATE.replace("TABLE", heading)
        start, rest = table.split("<tbody>")
        pattern, end = rest.split("</tbody>")
        page += start + "<tbody>"
        for i in range(count):
            label = f"Test stop {i}"
            times = "8:15am | 1:15pm *"
            if name == "Kepler":
                label = "Test gate to " + label
            if name == "Queenstown" and i == 1:
                page += "<tr>"
            if name == "Routeburn Shelter" and i == 1:
                label = "Connecting bus to Test stop (from Test town)"
                times = "3:00pm"
            if name == "Te Anau" and i == 0:
                times = "7:35am (Stopover in Test town)"
            page += pattern.replace("LABEL", label).replace("TIME", times)
        if name == "Kepler":
            page += ("<tr><td>Kepler Loop Package</td><td>Choose your bus and/or ferry connections "
                     "<td><a>See Options</a></td></tr>")
        page += "</tbody>" + end
    return page + "Key:<br>* On demand only<p>Bookings are essential</p></html>"


def check_fixture():
    start, end, rows = cli.parse(sample(), date(2026, 5, 2))
    assert start == date(2025, 11, 1) and end == date(2026, 5, 2)
    assert len(rows) == 29 and rows[0]["departures"] == ["7:35am (Stopover in Test town)"]
    assert rows[-1]["departures"] == ["8:15am", "1:15pm *"]
    transfer, = [r for r in rows if r["connection"]]
    assert transfer["from"] == "Test town" and transfer["to"] == "Test stop"
    assert rows[-2]["from"] == "Test gate"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: all seven tables and connections")
    try:
        data = cli.lookup(Namespace(table=None))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        assert data["meta"]["returned"] == data["meta"]["total"] == 29
        assert {r["table"] for r in data["results"]} == set(cli.TABLES)
        print("[PASS] live 29 routes", data["meta"]["latest_data"])
