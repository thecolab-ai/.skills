#!/usr/bin/env python3
"""Exercise a sample card and one live programme page."""
import json
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def card(row):
    return f'''<div class="listing__item cell">
        <span class="listing__date listing__date--grid">{row['dates']}</span>
        <a href="{cli.BASE}{row['path']}" class="listing__title"><span>{row['title']}</span></a>
        <a href="/space" class="listing__location">{row['venue']}</a>
        <span class="listing__date listing__date--list">{row['dates']}</span></div>'''


def page(body, term=""):
    return f'''<title>What&#039;s On - Capital Venues &amp; Events</title><main>
        <form method="get" id="views-exposed-form-cve-events-whats-on-tiles-and-list">
        <input name="keywords" value="{term}" /></form>
        <div class="view grid-list__listing">{body}</div></main></html>'''


def fixture(doc, *args, final=None):
    def response(url, **kwargs):
        return doc.encode(), "text/html", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response):
        return cli.read(args, date(2026, 12, 23))


def check_fixture():
    data = fixture(page(card(SAMPLE), "show"), "--keyword", "show")
    row, = data["results"]
    assert row["title"] == "Sample & Show" and row["venue"] == "Sample Hall"
    assert row["start"] == "2026-12-21" and row["end"] == "2027-01-03"
    assert data["meta"]["total"] == 1 and not data["meta"]["partial"]


if __name__ == "__main__":
    check_fixture()
    data = cli.read([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network error", data["error"])
        else:
            raise SystemExit(data["error"])
    else:
        assert data["meta"]["returned"] == len(data["results"]) > 0
        print("[PASS] pages and first page cards", data["meta"]["pages"], data["meta"]["returned"])
