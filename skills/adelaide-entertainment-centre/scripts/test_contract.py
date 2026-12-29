#!/usr/bin/env python3
"""Offline venue date, room and access checks."""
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


ICE = cli.URL + "ice/"
DETAIL = ('<html><main><h1 class="mb-0">Ice Game</h1>'
          '<p class="wp-block-paragraph">Friday 9 July 2027- 7:00pm Arena</p></main></html>')


def lookup(*args, page=PAGE, code=0, final=cli.URL, detail="", detail_url=ICE):
    source = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=[source, (detail.encode(), "text/html", detail_url)]) as fetch:
        result = cli.lookup(args)
    if fetch.call_count > 1:
        assert fetch.call_args.args[0] == ICE
    assert result.get("error", {}).get("code", 0) == code, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    return result


def checks():
    names = PAGE.replace(">Show<", ">Outlander<")
    assert [r["title"] for r in lookup("--find", "&", page=names)["results"]] == ["Home & Away"]
    assert lookup("--find", "Home&Away", page=PAGE.replace("&amp;", "and"))["results"][0]["title"] == "Home and Away"
    lookup(page=PAGE + '<a href="?page=2" class="next page-numbers">Next</a>', code=6)
    lookup(final=cli.URL + "other/", code=6)
    row, = lookup("--room", "arena", "--find", "ice", detail=DETAIL)["results"]
    assert row["room"] == "Arena" and row["room_source_url"] == ICE and "7:00pm" in row["detail_label"]
    for bad in (DETAIL.replace("Ice Game", "Show"), DETAIL.replace("9 July", "10 July"), DETAIL[:-7],
                DETAIL.replace("7:00pm", "27:65pm")):
        lookup("--room", "Arena", "--find", "ice", detail=bad, code=6)
    lookup("--room", "Arena", "--find", "ice", detail=DETAIL, detail_url=cli.URL, code=6)
    assert lookup("--find", "Hōme and Away")["results"][0]["title"] == "Home & Away"
    assert lookup("--find", "DC", page=PAGE.replace(">Show<", ">D.C.<"))["results"][0]["title"] == "D.C."
    odd = lookup(page=PAGE.replace("post-card", "different", 1))
    assert len(odd["results"]) == 2 and odd["meta"]["skipped"][0]["title"] == "Home & Away"
    lookup(page=PAGE + '<link rel=next href="?page=2">', code=6)
    rows = lookup()["results"]
    assert rows[0]["title"] == "Home & Away" and rows[1]["room"] is None
    assert rows[-1]["first_date"] == "2027-07-16" and rows[-1]["last_date"] == "2027-07-17"
    assert lookup("--find", "SHOW", "--date", "2027-07-17")["results"] == rows[2:]
    rooms = lookup("--room", "arena")
    assert lookup("--room", " “Arēna” ")["results"] == rooms["results"]
    assert rooms["results"] == rows[:1] and rooms["meta"]["skipped"][0]["title"] == "Ice Game"
    assert lookup("--date", "2027-07-09", "--room", "Arena", code=6)["meta"]["partial"]
    for args in (("--room", "unknown"), ("--date", "2027-02-29"), ("--find", " "), ("--find", "missing")):
        lookup(*args, code=2)
    for bad in (PAGE.replace("Thu 24", "Fri 24"), PAGE.replace("game/", "game?x"),
                PAGE.replace("Fri 9", "Bad 9"), PAGE.replace(CARDS[1], CARDS[0])):
        partial = lookup(page=bad)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert len(partial["results"]) == 2 and partial["meta"]["listed"] == 3
    for bad in ("", PAGE[:-8], PAGE.replace("<html>", '<html><link rel="next">'), PAGE.replace("post-loop", "other"),
                PAGE.replace("card-subtitle", "changed"), PAGE.replace("2026", "2020").replace("2027", "2021")):
        lookup(page=bad, code=6)
    lookup(page=cli.nzfetch.RateLimited("429"), code=4)
    lookup(page=cli.nzfetch.Blocked("403"), code=4)
    lookup(page=cli.nzfetch.FetchError("timeout"), code=5)


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")


def check_empty_listing():
    blank = PAGE.replace("".join(CARDS), "")
    for page in (blank, blank.replace("</div>", "unavailable</div>"), PAGE.replace("post-card", "renamed")):
        lookup(page=page, code=6)


if __name__ == "__main__":
    check_empty_listing()
    checks()
    raise SystemExit(run_contract_test(SKILL))
