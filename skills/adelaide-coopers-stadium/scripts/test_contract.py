#!/usr/bin/env python3
"""Offline venue date, schedule and access checks."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text())
CARDS = [SAMPLE["card"].format(label=label, slug=slug, title=title) for label, slug, title in SAMPLE["events"]]
PAGE = ('<html><main><div class="container pt-2 pb-5 event-items"><div class="row" id="post-loop">'
        + "".join(CARDS) + "</div></div></main></html>")


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=tz)


DETAIL = SAMPLE["detail"]


def lookup(*args, page=PAGE, detail=DETAIL, code=0):
    with patch.object(cli, "datetime", Clock), patch.object(cli, "fetch_text", side_effect=[page, detail]):
        result = cli.lookup(args)
    assert result.get("error", {}).get("code", 0) == code, result
    assert result["meta"]["source_url"].startswith(cli.URL) and result["meta"]["retrieved_at"].endswith("Z")
    return result


def checks():
    rows = lookup()["results"]
    assert rows[0]["title"] == "Home & Away" and rows[0]["first_start"] == "2026-12-27T16:20+10:30"
    assert lookup("--find", "CUP")["results"] == rows[1:] and rows[1]["first_start"].endswith("+09:30")
    assert lookup("--date", "2026-12-27")["results"] == rows[:1]
    result = lookup("--schedule", "game")
    match = result["results"][0]
    assert match["running_times"][0] == "4:00pm – Gates 5 & 10 Open" and len(match["running_times"]) == 6
    assert not match["caution"] and result["meta"]["source_url"] == match["url"]
    odd = lookup("--schedule", "game", detail=DETAIL.replace("Match Finish", "Match Start"))
    assert odd["results"][0]["caution"]
    for args in (("--schedule", "unknown"), ("--schedule", "../"), ("--date", "2027-02-29"),
                 ("--find", " "), ("--find", "missing")):
        lookup(*args, code=2)
    for bad in (PAGE.replace("Sunday", "Monday"), PAGE.replace("game/", "game?x"),
                PAGE.replace("Saturday", "Bad"), PAGE.replace(CARDS[1], CARDS[0])):
        partial = lookup(page=bad)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert len(partial["results"]) == 1 and partial["meta"]["listed"] == 2
    for bad in ("", PAGE[:-8], PAGE.replace("<html>", '<html><link rel="next">'),
                PAGE.replace("<html>", "<html><link rel=next href='page/2'>"), PAGE.replace("post-loop", "other"),
                PAGE.replace("card-subtitle", "changed")):
        lookup(page=bad, code=6)
    for bad in (DETAIL[:-8], DETAIL.replace("2026-10", "2030-10"), DETAIL.replace("game/", "cup/"),
                DETAIL.replace("27 Dec", "28 Dec"), DETAIL.replace("<br>7", "7"), DETAIL.replace("7:30", "1:30"),
                DETAIL.replace("4:20pm –", "4:40pm –"), DETAIL.replace("When", "Where")):
        lookup("--schedule", "game", detail=bad, code=6)
    lookup(page=cli.nzfetch.RateLimited("429"), code=4)
    lookup("--schedule", "game", detail=cli.nzfetch.Blocked("403"), code=4)
    lookup(page=cli.nzfetch.FetchError("timeout"), code=5)


def check_pairings():
    page = PAGE.replace("Home &amp; Away", "Adelaide United Men v Example &amp; Adelaide United Women v Demo")
    for term in ("Adelaide United vs Example", "Adelaide United versus Demo", "Wōmen’s", "United Men’s v Example"):
        assert lookup("--find", term, page=page)["results"][0]["slug"] == "game"
    lookup("--find", "Women v Example", page=page, code=2)
    lookup("--find", "Men’s v Demo", page=page, code=2)
    assert lookup("--find", "Men’s", page=page.replace("United Men", "United Women"), code=2)["error"]
    combined = PAGE.replace("Home &amp; Away", "Adelaide United Men &amp; Women v Example")
    for term in ("Adelaide United Men’s vs Example", "Adelaide United Women’s v Example"):
        assert lookup("--find", term, page=combined)["results"][0]["slug"] == "game"
    intro = ('<h3 class="wp-block-heading"><strong>Event Details</strong></h3>'
             '<p class="wp-block-paragraph">Two&nbsp;games.</p>'
             '<p class="wp-block-paragraph">Demo first, <strong>then</strong> Example.</p>'
             '<p class="wp-block-paragraph">Know before you go: terms</p>')
    detail = DETAIL.replace("<section>", intro + "<section>")
    row = lookup("--schedule", "game", detail=detail)["results"][0]
    assert row["event_details"] == ["Two games.", "Demo first, then Example."]
    assert row["running_times"][3] == "7:30pm – First half"
    assert lookup("--schedule", "game")["results"][0]["event_details"] == []
    lookup("--schedule", "game", detail=DETAIL.replace("Home &amp; Away", "Hōme &amp; Away"))
    partial = lookup(page=PAGE.replace("post-card", "unknown", 1))
    assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["skipped"][0]["title"] == "Home & Away"
    assert partial["results"][0]["slug"] == "cup"
    partial = lookup(page=PAGE.replace("card-title", "unknown", 1))
    assert partial["meta"]["skipped"][0]["title"] == "game"


def check_empty():
    empty = PAGE.replace("".join(CARDS), "")
    lookup(page=empty, code=6)
    lookup(page=empty.replace("</main>", "Maintenance</main>"), code=6)
    lookup(page=empty.replace("</html>", "<a rel='next'>Next</a></html>"), code=6)
    lookup(page=PAGE.replace("post-card", "changed"), code=6)
    lookup("--find", "Home", page=PAGE.replace("Sunday", "Monday"), code=6)


def check_combined_teams():
    page = PAGE.replace("Home &amp; Away", "Adelaide United Men &amp; Women v Example Men &amp; Women")
    for query in ("Adelaide United Wōmen’s vs Example Women", "Adelaide United v Example Women",
                  "Example Women", "Adelaide United Men v Example Men", "Men & Women",
                  "Adelaide United v Example Men & Women"):
        assert lookup("--find", query, page=page)["results"][0]["slug"] == "game"
    for query in ("Adelaide United Women vs Example Men", "Adelaide United Men v Example Women",
                  "Women vs Example Men"):
        lookup("--find", query, page=page, code=2)


def check_second_page():
    lookup(page=PAGE.replace("</main>", '<a href="?page=2" rel="nofollow next">More</a></main>'), code=6)


def check_redirects():
    url = cli.URL
    body = PAGE.encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", url.rstrip("/"))):
        assert cli.fetch_text(url) == body.decode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", url + "game/")):
        try:
            cli.fetch_text(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Unexpected redirect accepted")


if __name__ == "__main__":
    check_redirects()
    check_empty()
    check_pairings()
    check_combined_teams()
    check_second_page()
    assert "Stale" in lookup(page=PAGE.replace("2026", "2015").replace("2027", "2016"))["meta"]["notice"]
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(SKILL))
