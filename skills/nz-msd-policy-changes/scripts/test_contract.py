#!/usr/bin/env python3
"""Offline checks: both page layouts, date ranges, quiet weeks, repeats and failures."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli
from offline import ask, failures, kit, run
from smoke_test import PAGES, fixture

from contract_test import audit_skill

Y2026 = cli.YEAR.format(2026)


def ranges():
    for end, start in (("2026-04-06", "2026-03-31"), ("2026-09-28", "2026-09-22")):
        week = ask(cli, PAGES, "changes", "--until", end)
        assert week["meta"]["since"] == start and week["meta"]["until"] == end
    assert ask(cli, PAGES, "changes", "--days", "1", "--until", "2026-12-25")["results"] == []
    ask(cli, PAGES, "changes", "--days", "9999999999", code=2)
    ask(cli, PAGES, "changes", "--until", "2027-01-02", code=2)
    ask(cli, PAGES, "changes", "--until", "0001-01-01", code=2)
    page = {"sections": [{"level": 2, "heading": "20 December 1999", "lines": ["No introduction"], "links": []}]}
    assert cli.entries(page, Y2026)[0][0]["change_date"] == "1999-12-20"
    page["sections"][0].update(lines=["New rates", "[table 1]"], tables=[[["Area 1", "From 1 April 2000"], ["One", "$165"]]])
    entry = cli.entries(page, Y2026)[0][0]
    assert cli.holds(["$165"], entry) and entry["dates_in_text"] == ["2000-04-01"]
    assert entry["lines"] == ["New rates", "Area 1 | From 1 April 2000", "One | $165"]
    both = ask(cli, PAGES, "changes", "--since", "2026-11-01", "--limit", "500")
    dates = [e["change_date"] for e in both["results"]]
    assert dates == sorted(dates, reverse=True) and {"2026-12-07", "2026-11-30", "2026-11-02"} <= set(dates)
    assert {e["source_url"] for e in both["results"]} == {cli.HOME, Y2026} and not both["meta"]["partial"]
    assert both["meta"]["pages_read"] == [cli.HOME, Y2026]
    quiet = ask(cli, PAGES, "changes", "--since", "2026-12-25")
    assert quiet["results"] == [] and quiet["meta"]["latest_data"] == "2026-12-24" and "newest listed change" in quiet["meta"]["warnings"][-1]
    code, out, _ = run(cli, PAGES, "changes", "--since", "2026-12-25")
    assert code == 0 and "No listed changes." in out and "2026-12-24" in out
    old = ask(cli, PAGES, "changes", "--since", "1999-01-01", "--until", "1999-12-31")["results"]
    assert [e["change_date"] for e in old] == ["1999-12-20", "1999-11-25", "1999-11-22"] and old[0]["topic"] is None and old[0]["lines"]
    two = ask(cli, PAGES, "changes", "--since", "2025-12-01")
    assert two["meta"]["pages_read"] == [cli.HOME, Y2026, cli.YEAR.format(2025)]
    cut = ask(cli, PAGES, "changes", "--since", "2026-11-01", "--limit", "2")
    assert cut["meta"]["truncated"] and cut["meta"]["partial"] and len(cut["results"]) == 2 and "newest 2 of" in cut["meta"]["warnings"][-1]


def words():
    lake, = ask(cli, PAGES, "changes", "--days", "60", "--match", "LAKE alice")["results"]
    assert lake["dates_in_text"] == ["2026-12-07", "2025-08-01"] and lake["change_date"] == "2026-12-07"
    none = ask(cli, PAGES, "changes", "--days", "60", "--match", "submarine")
    assert none["results"] == [] and none["meta"]["changes_in_range"] > 5
    for argv in (["--since", "soon"], ["--since", "2027-01-05"], ["--since", "2026-12-02", "--until", "2026-12-01"], ["--match", "!"],
                 ["--days", "0"], ["--days", "5", "--since", "2026-12-01"], ["--since", "2015-01-01"], ["--limit", "0"],
                 ["--since", "1998-01-01", "--until", "1999-01-01"], ["--topic", "x"], ["--match", ""]):
        ask(cli, PAGES, "changes", *argv, code=2)


def odd_pages():
    # An entry that is on the front page and in the archive is shown once.
    home = PAGES[cli.HOME]
    topic = PAGES[Y2026].split("<h3>")[2].split("</div>")[0]
    copied = ('<p class="home-date">30 November 2026</p><div><p class="map-homechangetopictop">' + topic.replace("</h3>", "</p>", 1) + "</div>")
    twice = {**PAGES, cli.HOME: home.replace('<p class="home-date">', copied + '<p class="home-date">', 1)}
    span = ("changes", "--since", "2026-11-30", "--limit", "500")
    assert ask(cli, twice, *span)["meta"]["matched"] == ask(cli, PAGES, *span)["meta"]["matched"]
    # One unreadable date does not cost the rest, and is reported.
    bad = {**PAGES, cli.HOME: home.replace("22 December 2026", "Yesterday")}
    part = ask(cli, bad, "changes", "--days", "30")
    assert part["meta"]["partial"] and "Yesterday" in part["meta"]["unreadable_dates"][0] and part["results"]
    assert "Social workers" not in [e["topic"] for e in part["results"]]
    ask(cli, bad, "changes", "--days", "30", "--match", "definition", code=6)
    # The front page holds the newest changes, so losing it can never read as a quiet week.
    down = {**PAGES, cli.HOME: kit.nzfetch.FetchError("timed out")}
    ask(cli, down, "changes", code=5)
    assert ask(cli, down, "changes", "--days", "60")["meta"]["failed"][0]["url"] == cli.HOME
    ask(cli, {**PAGES, cli.HOME: home.replace("home-date", "other")}, "changes", code=6)
    # In January the new year has no archive page yet.
    with patch.object(cli, "today", lambda: date(2027, 1, 3)):
        january = ask(cli, PAGES, "changes", "--days", "20")
        assert january["meta"]["pages_read"] == [cli.HOME, Y2026] and january["results"][0]["change_date"] == "2026-12-24"
    failures(cli, "changes")


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixture()
    with patch.object(cli, "today", lambda: date(2026, 12, 30)):
        ranges()
        words()
        odd_pages()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
