#!/usr/bin/env python3
"""Offline repository and waka ama calendar contracts."""
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixtures, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def check_event_answers():
    page, detail = SAMPLE["index"], SAMPLE["event"]
    with patch.object(cli, "fetch_text", return_value=page):
        for lake in ("Karāpiro", "Karapiro"):
            row, = run("--search", lake)[1]["results"]
            assert row["venue"] == "Lake Karaapiro"
        assert run("--month", "2027-03")[0] == 6
    host = ('<p class="event-lookup__card--title">Host:</p>'
            '<p class="event-lookup__card--value">Sample &amp; Club</p>')
    full = detail.replace("<h2", host + "<h2")
    args = ("--event", "2413")
    with patch.object(cli, "fetch_text", side_effect=[page, full, page, full]):
        assert run(*args)[1]["results"][0]["host"] == "Sample & Club"
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0
        assert "Host Sample & Club" in out.getvalue()
    with patch.object(cli, "fetch_text", side_effect=[page, detail]):
        assert run(*args)[1]["results"][0]["host"] is None
    for bad in (full.replace("Host:", "New:"), full.replace(host, host * 2),
                full.replace("<li>Roster", "<div>Roster").replace("11:59pm</li></ul>", "11:59pm</div></ul>")):
        with patch.object(cli, "fetch_text", side_effect=[page, bad]):
            assert run(*args)[0] == 6
    split = full.replace("</li><li>Roster", "</li></ul><ul><li>Roster")
    with patch.object(cli, "fetch_text", side_effect=[page, split]):
        assert "Roster Close" in run(*args)[1]["results"][0]["online_deadlines"]
    linked = full.replace("</ul>", '<li><a href="/entries">Open entry list</a></li></ul>')
    for variant in (linked, full.replace("Entries</h2>", "Entries </h2>")):
        with patch.object(cli, "fetch_text", side_effect=[page, variant]):
            assert "Roster Close" in run(*args)[1]["results"][0]["online_deadlines"]
    for bad in (full.replace("<li>Roster", "<li><del>Roster").replace("pm</li></ul>", "pm</del></li></ul>"),
                full.replace("Sample &amp; Club", "<s>Sample &amp; Club</s>"),
                full.replace("</ul>", "</ul><p>Roster Close: changed</p>")):
        with patch.object(cli, "fetch_text", side_effect=[page, bad]):
            assert run(*args)[0] == 6
    for markup in ('<li class="date">Roster', '<li><a href="#date">Roster</a>'):
        with patch.object(cli, "fetch_text", side_effect=[page, full.replace("<li>Roster", markup)]):
            assert "Roster Close" in run(*args)[1]["results"][0]["online_deadlines"]


def check_mixed_calendar():
    page = SAMPLE["index"]
    card = page[page.index("<a href="):page.index("</a>") + 4]
    other = card.replace("2413", "8000").replace("Sprint Nationals", "Example Cup")
    for bad in (other.replace("Example Cup", "<del>Example Cup</del>"),
                other.replace(">16<", ">32<"), other.replace(">16<", ">10<"),
                other.replace("fa-route", "other"), other.replace("8000", "bad"),
                other.replace("8000", "2413"), other.replace("Sprints", "\ufffd")):
        mixed = page.replace(card, card + bad)
        with patch.object(cli, "fetch_text", return_value=mixed):
            status, data = run()
            assert status == 0 and [r["event_id"] for r in data["results"]] == ["2413"]
            assert data["meta"]["skipped_count"] == 1 and "Example Cup" in data["meta"]["skipped"][0]
            assert run("--search", "Example Cup")[0] == 6
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main([]) == 0
            assert "Skipped" in out.getvalue() and "Example Cup" in out.getvalue()
    for extra in ("Unavailable", '<a href="/news">New layout</a>', '<a href="broken">',
                  '<h3 class="mt-5 pt-3"><strong>Dec 2026</strong></h3>',
                  "<!-- COACHING COURSES -->" + other):
        with patch.object(cli, "fetch_text", return_value=page.replace(card, card + extra)):
            assert run()[0] == 6


def check_empty_listing():
    page = SAMPLE["index"]
    for pager in ('<a rel=next href="?page=2">More</a>',
                  '<link REL = "alternate next" href="?page=2">',
                  '<nav class="archive pagination"><a href="?page=2">2</a></nav>'):
        with patch.object(cli, "fetch_text", return_value=pager + page):
            assert run()[0] == 6, pager
    empty = page.split("<a href=")[0] + page.split("</a>")[1]
    with patch.object(cli, "fetch_text", return_value=empty):
        status, result = run("--event", "2413")
        assert status == 0 and result["results"] == []
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main([]) == 0 and "No events listed" in out.getvalue()
        assert run("--month", "2027-02")[0] == 6
    mixed = page.replace("Copy", '<h3 class="mt-5 pt-3"><strong>Feb 2027</strong></h3>Copy')
    with patch.object(cli, "fetch_text", return_value=mixed):
        status, result = run()
        assert status == 0 and result["results"][0]["event_id"] == "2413"
        assert "2027-02" in result["meta"]["warning"] and result["meta"]["partial"]
        assert run("--month", "2027-02")[0] == 0
    with patch.object(cli, "fetch_text", side_effect=[mixed, SAMPLE["event"]]):
        assert run("--event", "2413")[0] == 0
    for bad in (empty.replace("mt-5", "other"), mixed.replace("Copy", "Unavailable Copy"), page.replace("events__item", "other"), empty.replace("Copy", "unavailable Copy")):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert run("--event", "2413")[0] == 6
    replies = [(page.encode(), "", cli.CALENDAR + "/"), (SAMPLE["event"].encode(), "", cli.CALENDAR)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
        assert run("--event", "2413")[0] == 6


if __name__ == "__main__":
    check_empty_listing()
    check_event_answers()
    check_mixed_calendar()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
