#!/usr/bin/env python3
"""Check reduced listings and both live calendars."""
from datetime import date
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
CARD, PANEL = SAMPLE["card"], SAMPLE["panel"]
URL = "https://www.allianzstadium.com.au/events"


def page(cards=CARD):
    # Recreate the venue stream with detached date fields referenced by ID.
    import re
    selector = {"name": "months", "param": "month", "options": [{"name": "January 2027", "value": "January-2027"}]}
    stream = [json.dumps(selector, separators=(",", ":"))]
    for i, card in enumerate(re.findall(r"<article>(.*?)</article>", cards)):
        link, title = re.search(r'href="([^"]+)".*?class="sr-only"[^>]*>(.*?)</span>', card).groups()
        category, day, clock = re.findall(r"<p[^>]*>(.*?)</p>", card)
        stream.append(json.dumps(["$", "article", None, {"children": [
            ["$", "a", None, {"href": link, "children": ["$", "span", None, {
                "data-atom": "text", "className": "sr-only", "children": title}]}],
            ["$", "p", None, {"data-atom": "category" if 'data-atom="category"' in card else "other",
                              "hidden": "hidden" in category, "children": category}],
            f"$L{i:x}"]}], separators=(",", ":")))
        stream.append(f"{i:x}:" + json.dumps([["$", "p", None, {"children": x}] for x in (day, clock)]))
    data = json.dumps("\n".join(stream))
    wrappers = '<div class="atom-card event"><article></article></div>' * cards.count("<article>")
    return (f'<html><title>Events | Allianz Stadium</title>{wrappers}'
            f'<script>self.__next_f.push([1,{data}])</script></html>')


def detail(panel=PANEL):
    return '<html><h1>Example double header</h1><p>Saturday, January 2</p>' + panel + '</html>'


def fixture():
    rows, skipped = cli.calendar(page(), "Allianz Stadium", URL, date(2026, 12, 24))
    row, = rows
    assert row["url"] == URL + "/example"
    assert row["calendar_time"] == "4:50 PM" and row["start_date"] == "2027-01-02" and not skipped
    assert cli.details(detail(), row)["timings"] == [{"label": "Gates Open", "time": "4:30 PM"}]


if __name__ == "__main__":
    fixture()
    print("[PASS] reduced event and panel")
    for key in cli.VENUES:
        data = cli.lookup([key])
        if "error" in data and data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
            continue
        assert "error" not in data, data.get("error")
        m = data["meta"]
        assert m["returned"] == m["total"] > 0 and not m["partial"], m
        print("[PASS]", key, m["total"])
