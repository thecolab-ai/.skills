#!/usr/bin/env python3
"""Check section structure offline and read the complete time table live."""
from argparse import Namespace
from pathlib import Path

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def sample(topic):
    number, heading, count = cli.PAGES[topic][1:]
    card = (FIXTURES / f"{topic}.html").read_text(encoding="utf-8")
    page = (f'<html><link href="{cli.BASE}wp-json/wp/v2/pages/{number}"><article>'
            f'<div class="et_pb_text_inner">{heading}</div>')
    if topic == "notices":
        page += '<div class="et_pb_text_inner">Example trail status introduction.</div>'
    stops = ["A", "B", "Ōtara", "D", "E", "F", "G", "H"]
    for i in range(count):
        page += card.replace("START", stops[i]).replace("END", stops[i + 1])
    return page + "</article></html>"


def check_fixture():
    rows = cli.sections(sample("times"), "times")
    assert len(rows) == 7 and rows[1]["section"] == "B to Ōtara"
    assert rows[1]["distance"] == "5km" and rows[1]["biking_time"] == "0.5 – 2 hours"
    assert rows[-1]["tramping_time"] == "1 – 3 hours"
    rows = cli.sections(sample("notices"), "notices")
    assert len(rows) == 6 and rows[0]["published_label"] == "CLOSED"
    assert rows[-1]["advisory"] == "Sample & text"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: section order, units and status fields")
    try:
        result = cli.lookup(Namespace(topic="times", place=""), cli.BASE + cli.PAGES["times"][0])
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error:", exc)
    else:
        assert len(result["results"]) == 7 and result["meta"]["partial"]
        print("[PASS] seven travel sections, page modified", result["meta"]["latest_data"])
