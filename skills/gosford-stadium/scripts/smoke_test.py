#!/usr/bin/env python3
"""Check timing exceptions and one live stadium calendar."""
from datetime import datetime
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T12:00:00+11:00")
START = f'<html><meta property="article:modified_time" content="{SAMPLE["modified"]}">'
DETAIL = START + SAMPLE["detail"] + "</html>"


def card(slug, title, label):
    return (f'<h3 class="event-card__title wp-block-post-title"><a href="{cli.BASE}events/{slug}/">'
            f'{title}</a></h3><p class="event-card__date wp-block-paragraph">{label}</p>'
            '<div class="event-card__actions"></div>')


PAGE = START + "".join(card(*args) for args in SAMPLE["cards"]) + "</html>"


def check_fixture():
    rows, count, stamp = cli.calendar(PAGE, NOW)
    assert len(rows) == 2 and count == 3 and stamp == SAMPLE["modified"]
    assert rows[1]["listed_date"] == "2027-01-02" and "12:00" not in str(rows)
    info = cli.detail(DETAIL, rows[0], NOW)
    assert info["timing_lines"] == ["Gates Open – 2pm", "ALW Kick Off – 3:15pm", "ALM Kick Off – 7:30pm"]
    print("[PASS] fixture calendar, closure exclusion and independent kickoffs")


def main():
    check_fixture()
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"]) > 0
    assert all(r["event_url"].startswith(cli.BASE + "events/") for r in data["results"])
    print("[PASS] live events", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
