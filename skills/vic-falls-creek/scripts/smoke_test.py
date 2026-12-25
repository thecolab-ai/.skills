#!/usr/bin/env python3
"""Exercise all three sections with a single live request."""
from datetime import datetime
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
LIFT, RUN = SAMPLE["lift"], SAMPLE["run"]


def page(kind="lifts", rows=LIFT):
    tab, title, columns = cli.TABS[kind]
    labels = "".join(f"<th>{c}</th>" for c in columns)
    table = f'<table><thead>{labels}</thead><tbody id="liftItemsX">{rows}</tbody></table>'
    if kind == "runs":
        table = "".join(f"<h2>{color} Level</h2>{table}" for color in ("Green", "Blue", "Black"))
    return (f'<html><title>Lifts & Terrain | Falls Creek Ski Resort</title><a href="#{tab}" role="tab">{title}</a>'
            f'<div role="tabpanel" id="{tab}"><h2>Lifts Expected To Open</h2>'
            '<p>Last Update: <span>Thu 24 December, 02:42AM</span></p>'
            f'<p>{SAMPLE["legend"]}</p>{table}</div></html>')


def fixture():
    now = datetime(2026, 12, 24)
    rows, m = cli.parse(page(), "lifts", now)
    assert rows[0]["reported_status"] == "Closed" and rows[0]["listed_hours"] == "8:30AM - 5:00PM"
    assert m["freshness"] == "unknown" and not m["partial"]
    rows, m = cli.parse(page("runs", RUN), "runs", now)
    assert len(rows) == 3 and rows[1]["level"] == "Blue Level" and rows[1]["reported_status"] == "Open"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture reduced rows")
    try:
        body = cli.nzfetch.fetch_text(cli.URL, allowed_hosts={cli.HOST}, timeout=15, max_bytes=1500000)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP]", exc)
    else:
        for kind in cli.TABS:
            rows, m = cli.parse(body, kind, datetime.now(cli.ZoneInfo(cli.ZONE)))
            assert len(rows) == m["total"] > 0 and not m["skipped"], m
            print("[PASS] live", kind, m["total"], m["latest_data"], m["warnings"])
