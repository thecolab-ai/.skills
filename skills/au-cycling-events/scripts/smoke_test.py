#!/usr/bin/env python3
"""Check a reduced card and a live calendar page."""
from datetime import date
import json
from pathlib import Path

import cli

CARD = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())["card"]


def page(body=CARD, nav="", state=""):
    controls = "".join(f'<select id="{field}"><option value="{state if field == "state" else ""}" '
                       'selected=""></option></select>' for field in ("state", "discipline", "level", "type"))
    return (f'<html><main><h1>Events</h1>{controls}<button>Upcoming</button><ul><li><a>Clear filters</a></li></ul>'
            f'<ul class="divide-secondary grid divide-y">{body}</ul>'
            f'<div class="md:pt-18 flex justify-center pt-12">{nav}</div></div></main></html>')


def fixture():
    rows, meta = cli.parse(page(), 1, {}, date(2026, 12, 1))
    row, = rows
    assert row["disciplines"] == ["Road", "Para Cycling"]
    assert row["title"] == "Example & Series"
    assert (row["start_date"], row["end_date"]) == ("2029-02-26", "2029-03-01")
    assert meta["paging_complete"] and not meta["partial"]


if __name__ == "__main__":
    fixture()
    print("[PASS] reduced event card")
    data = cli.lookup([])
    if "error" in data and data["error"]["code"] in (4, 5):
        print("[SKIP]", data["error"]["message"])
    else:
        assert "error" not in data, data.get("error")
        m = data["meta"]
        assert len(data["results"]) == m["page_total"] > 0 and not m["skipped"]
        print("[PASS]", m["returned"], "events on page 1 of", m["pages"])
