#!/usr/bin/env python3
"""Check all calendar cards from two public pages."""
from datetime import date, datetime
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import cli

CARD = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())["card"]


def page(cards=CARD, national=False):
    url = cli.NATIONAL if national else cli.STATES
    if national:
        body = "<h2>2027 AGE GROUP</h2>" + cards
    else:
        body = "".join(f"<p>Race across the {key.upper()} Championship Series, featuring one championship "
                       f"events in the 26/27 season.</p>{cards if key == 'sa' else CARD}" for key in cli.SERIES[1:])
    return (f'<html><link rel="canonical" href="{url}" /><meta property="article:modified_time" '
            f'content="2026-10-10T00:00:00+00:00" /><article id="post">{body}</article></html>')


def fixture():
    rows, meta = cli.parse(page(), "sa", date(2026, 12, 1))
    row, = rows
    assert row["date"] == "2027-03-19" and row["discipline"] == "Sprint Triathlon"
    assert row["details"] == "Test Race Example Bay, SA World Qualification Event"
    assert meta["season"] == "26/27" and not meta["partial"]


if __name__ == "__main__":
    fixture()
    print("[PASS] reduced calendar")
    for url, keys in [(cli.NATIONAL, ["national"]), (cli.STATES, cli.SERIES[1:])]:
        try:
            html = cli.nzfetch.fetch_text(url, allowed_hosts={cli.HOST}, timeout=15, max_bytes=1000000)
        except cli.nzfetch.FetchError as exc:
            if isinstance(exc, cli.nzfetch.UnexpectedReply):
                raise
            print("[SKIP]", exc)
            continue
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        total = 0
        for key in keys:
            rows, meta = cli.parse(html, key, today)
            assert all(item["reason"] == "Outside published series years" for item in meta["skipped"]), meta
            total += meta["total"]
            print("[PASS]", key, len(rows), "of", meta["total"], "partial", meta["partial"])
        assert total == html.count('class="event-date"') > 0
