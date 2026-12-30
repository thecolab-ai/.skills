#!/usr/bin/env python3
"""Verify event cards and calendar paging offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


def invoke(code, responses, *args, rollover=False):
    dates = [datetime(2026, 12, 31)] * 4
    if rollover:
        dates[1] = datetime(2027, 1, 1)
    with patch.object(cli, "fetch_page", side_effect=responses) as fetch, redirect_stdout(io.StringIO()) as out, \
            patch.object(cli.nztime, "now", side_effect=dates):
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    if len(fetch.call_args_list) > 1:
        assert fetch.call_args_list[1].args[0].endswith("offset=1")
    return data


def check_fixture():
    row = invoke(0, [SAMPLE], "this-week", "--query", "central")["results"][0]
    assert row["title"] == "Meet & Greet Santa" and row["location"] == "Central Library"
    assert row["labels"] == ["It's free!", "12-24 Dec"] and "Children" in row["tags"]
    cafe = dict(SAMPLE, html=SAMPLE["html"].replace("Santa", "Learners' Cafe"))
    hit, = invoke(0, [cafe], "next-month", "--query", "Learners’ Café")["results"]
    assert hit["title"].endswith("Learners' Cafe")
    described = dict(SAMPLE, html=SAMPLE["html"].replace(
        "</a>", '<p class="line-clamp-3">LEGO &amp; Te Reo Maaori for whaanau.</p></a>'))
    for query in ("It’s free", "12–24 Dec", "lego", "Te Reo Māori", "whānau"):
        hit, = invoke(0, [described], "this-week", "--query", query)["results"]
        assert hit["description"] == "LEGO & Te Reo Maaori for whaanau."
    with patch.object(cli, "fetch_page", return_value=described), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["this-week"]) == 0
    assert hit["description"] in out.getvalue()
    doubled = dict(SAMPLE, html=SAMPLE["html"].replace("Santa", "Maaori whaanau"))
    for query in ("Maa", "whaa", "Māori", "whānau"):
        assert invoke(0, [doubled], "this-week", "--query", query)["results"][0]["title"].endswith("whaanau")
    corrupt = dict(described, html=described["html"].replace("LEGO", "�"))
    kept = invoke(0, [corrupt], "this-week", "--query", "Santa")
    assert kept["results"][0]["description"] is None and kept["meta"]["skipped"] == 0
    assert "description" in str(kept["warnings"])
    invoke(6, [corrupt], "this-week", "--query", "LEGO")
    nested = dict(described, html=described["html"].replace("LEGO", "<strong>LEGO</strong>"))
    assert invoke(0, [nested], "this-week", "--query", "LEGO")["results"] == [hit]
    invoke(6, [dict(SAMPLE, html="Offline" + SAMPLE["html"])], "this-week")
    first = dict(SAMPLE, hasMore=True, totalResults=2)
    last = dict(SAMPLE, nextOffset=2, totalResults=2,
                html=SAMPLE["html"].replace("meet-and-greet-santa", "story").replace("Central", "Dinsdale"))
    data = invoke(0, [first, last], "next-month", "--query", "dinsdale")
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    assert data["results"][0]["url"].endswith("/story")
    blank = dict(first, html=first["html"].replace("Central Library", ""))
    partial = invoke(0, [blank, last], "next-month")
    assert partial["results"][0]["location"] is None and "Santa" in str(partial["warnings"])
    invoke(6, [blank, last], "next-month", "--query", "Central")
    for bad in (first["html"].replace("href=", "broken="), first["html"].replace("<h2>", "<h4>")):
        doc = invoke(0, [dict(first, html=bad), last], "next-month")
        assert doc["meta"]["skipped"] == 1 and doc["results"][0]["location"] == "Dinsdale Library"
        assert "santa" in doc["warnings"][0].lower()
    damaged = dict(first, html=first["html"].replace("Meet &amp; Greet Santa", ""))
    kept = invoke(0, [damaged, last], "next-month", "--query", "Dinsdale")
    assert kept["meta"]["total"] == 2 and kept["meta"]["skipped"] == 1
    invoke(6, [damaged, last], "next-month", "--query", "unknown")
    page = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    with patch.object(cli, "fetch_page", return_value=page), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 31)), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["this-week"]) == 0
    assert "No events listed" in out.getvalue()
    empty = invoke(0, [page], "this-week")
    assert empty["results"] == [] and "No events listed" in empty["meta"]["warning"]
    for bad in (dict(page, error="offline"), dict(page, html="Unavailable"), dict(page, hasMore=True),
                dict(page, nextOffset=1), dict(page, totalResults=False), dict(page, html=[])):
        invoke(6, [bad], "this-week")
    invoke(6, [first, page], "next-month")
    endpoint = cli.URL + "/loadmore"
    body = json.dumps(page).encode()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = body, "application/json", endpoint + "/?offset=0&when=this%2Dweek"
        assert "error" not in cli.lookup(["this-week"])
        for suffix in ("", "?offset=0", "?when=this-week&offset=0&offset=1", "?when=next-week&offset=0"):
            fetch.return_value = body, "application/json", endpoint + suffix
            assert cli.lookup(["this-week"])["error"]["code"] == 6
        fetch.side_effect = [(json.dumps(batch).encode(), "application/json", endpoint + "?when=next-month&offset=0")
                             for batch in (first, last)]
        assert cli.lookup(["next-month"])["error"]["code"] == 6
    invoke(6, [first, dict(last, totalResults=3)], "next-month")
    invoke(6, [first, dict(last, html=SAMPLE["html"])], "next-month")
    invoke(6, [SAMPLE], "this-week", rollover=True)
    invoke(5, [first, cli.nzfetch.FetchError("unavailable")], "next-month")


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    invoke(2, [], "next-year")
    invoke(2, [], "this-week", "--query", " ")
    invoke(2, [SAMPLE], "this-week", "--query", "unknown")
    for bad in ({}, dict(SAMPLE, html=""), dict(SAMPLE, hasMore=True), dict(SAMPLE, nextOffset=2),
                dict(SAMPLE, html=SAMPLE["html"].replace("<h2>", "<h4>"))):
        invoke(6, [bad], "this-week")
    invoke(4, [cli.nzfetch.Blocked("403")], "this-week")
    limited = invoke(4, [cli.nzfetch.RateLimited("HTTP 429", retry_after="120")], "this-week")
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] location, labels, paging, midnight, invalid and unavailable calendars")
    return 0



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    raise SystemExit(main())
