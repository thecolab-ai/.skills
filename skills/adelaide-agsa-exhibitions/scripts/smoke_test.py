#!/usr/bin/env python3
"""Check reduced markup, then all four sections from one live page."""
from datetime import date, datetime
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import cli

CARD = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())["card"]
TOUR = (CARD.replace("/sample/", "/tour/").replace("data cost", "data location")
        .replace("Free entry", '<span><i class="fa-solid fa-location-dot"></i></span> Touring regionally'))


def page(current=CARD):
    blocks = []
    for section, cards in zip(cli.SECTIONS, [current, "", TOUR, TOUR]):
        tag = "h3" if section == "past" else "h2"
        blocks.append(f'<{tag} class="sr-only">{section.title()} exhibitions</{tag}>'
                      f'<ul class="exhibitions-list exhibitions-list--{section}">{cards}</ul>')
    return f'<html><link rel="canonical" href="{cli.URL}"/>' + "".join(blocks) + "</html>"


def fixture():
    rows, skipped = cli.parse(page(), "touring", date(2027, 1, 1))
    row, = rows
    assert row["title"] == "Sample & Study" and row["location"] == "Touring regionally"
    assert row["entry"] is None and row["also_listed"] == ["past"] and not skipped


if __name__ == "__main__":
    fixture()
    print("[PASS] reduced exhibition")
    try:
        html = cli.nzfetch.fetch_text(cli.URL, allowed_hosts={cli.HOST}, timeout=15, max_bytes=2000000)
    except cli.nzfetch.FetchError as exc:
        if isinstance(exc, cli.nzfetch.UnexpectedReply):
            raise
        print("[SKIP]", exc)
    else:
        today = datetime.now(ZoneInfo("Australia/Adelaide")).date()
        total = 0
        for key in cli.SECTIONS:
            rows, skipped = cli.parse(html, key, today)
            assert not skipped, skipped
            total += len(rows)
            print("[PASS]", key, len(rows))
        assert total == html.count('class="page-promo__link"') > 0
