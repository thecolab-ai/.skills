#!/usr/bin/env python3
"""Offline verification of nested paging, broken rows and public job detail."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, DAY, LIST, DETAIL, feed, fixtures, run
from contract_test import run_contract_test


def tests():
    fixtures()
    for argv in (["otago"], ["waikato", "--id", "../1"], ["waikato", "--find", "  "],
                 ["waikato", "--find", "job", "--id", "5"]):
        with patch.object(cli, "read_source") as fetch, redirect_stdout(io.StringIO()) as out:
            assert cli.main(argv + ["--json"]) == 2
            fetch.assert_not_called()
            assert json.loads(out.getvalue())["error"]["code"] == 2
    assert run("--id", "9876")["error"]["code"] == 2
    assert run("--find", "not a real job")["error"]["code"] == 2
    assert run(pages=(dict(LIST, TotalJobsCount=0, requisitionList=[]),))["results"] == []
    first, last = LIST["requisitionList"]
    for field, value in (("Title", ""), ("PostedDate", "2027-12-10"), ("Id", "a9"),
                         ("PrimaryLocation", None), ("PostingEndDate", "2026-12-23")):
        bad = dict(LIST, requisitionList=[dict(first, **{field: value}), last])
        result = run(pages=(bad,))
        assert result["meta"]["partial"] and result["meta"]["skipped"][0]["position"] == 1
        assert result["results"][0]["job_id"] == "4567"
        assert run("--id", "1234", pages=(bad,))["error"]["code"] == 6
    pages = [dict(LIST, Limit=1, Offset=i, requisitionList=[r]) for i, r in enumerate((first, last))]
    with patch.object(cli, "LIMIT", 1):
        assert run("--find", "music", pages=pages)["results"][0]["job_id"] == "4567"
        for bad in (pages[0], dict(pages[1], TotalJobsCount=3), dict(pages[1], requisitionList=[]),
                    dict(pages[1], SiteNumber="CX"), dict(pages[1], requisitionList=[first])):
            assert run(pages=(pages[0], bad))["error"]["code"] == 6
    with patch.object(cli, "read_source", return_value=dict(feed(LIST), hasMore=True)):
        assert cli.lookup(["wellington"], DAY)["error"]["code"] == 6
    for changes in (dict(Id="1234"), dict(Title="changed"), dict(ExternalPostedStartDate="2026-01-11"),
                    dict(ExternalPostedEndDate="2026-12-23T09:00:00Z")):
        assert run("--id", "4567", pages=(LIST, dict(DETAIL, **changes)))["error"]["code"] == 6
    winter = dict(DETAIL, ExternalPostedEndDate="2027-06-30T13:00:00Z")
    row, = run("--id", "4567", pages=(LIST, winter))["results"]
    assert row["posting_ends_at_nz"] == "2027-07-01T01:00:00+12:00"
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="25"), 4)):
        failure = run(pages=(exc,))
        assert failure["error"]["code"] == code and not failure["results"]
        if exc.retry_after:
            assert failure["error"]["retry_after"] == "25"


def check_summaries():
    first, last = LIST["requisitionList"]
    brief = "Part-time role with Te Kōkī – based in China."
    page = dict(LIST, requisitionList=[
        dict(first, ShortDescriptionStr=brief, WorkplaceType="On-site"),
        dict(last, ShortDescriptionStr=None, WorkplaceType="")])
    rows = run(pages=(page,))["results"]
    assert rows[0]["summary"] == brief and rows[0]["workplace"] == "On-site"
    assert rows[1]["summary"] is None and rows[1]["workplace"] is None
    for query in ("“part–time”", "te koki", "China", "on site", "pukenga"):
        assert run("--keyword", query, pages=(page,))["results"] == rows[:1]
    assert run("--find", "China", pages=(page,))["error"]["code"] == 2
    assert run("--keyword", "China")["error"]["code"] == 6  # missing summary field
    assert run("--keyword", " ’ ", pages=())["error"]["code"] == 2
    for field in ("ShortDescriptionStr", "WorkplaceType"):
        bad = dict(page, requisitionList=[dict(first, **{field: ["bad"]}), last])
        doc = run(pages=(bad,))
        assert doc["meta"]["skipped_count"] == 0 and doc["meta"]["field_issues"][0]["job_id"] == "1234"
        assert doc["results"] == [dict(rows[0], summary=None, workplace=None), rows[1]]
    contact = dict(page, requisitionList=[dict(first, ShortDescriptionStr="Email test@example.org or 04 123 4567"), last])
    summary = run(pages=(contact,))["results"][0]["summary"]
    assert "@" not in summary and "4567" not in summary
    with patch.object(cli, "read_source", return_value=feed(page)), patch.object(
            cli, "datetime") as clock, redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = DAY
        assert cli.main(["wellington", "--keyword", "China"]) == 0
    assert brief in out.getvalue() and "On-site" in out.getvalue()


def check_optional_damage():
    first, last = LIST["requisitionList"]
    damaged = dict(last, ShortDescriptionStr="bad\ufffd", WorkplaceType="On-site")
    page = dict(LIST, requisitionList=[first, damaged])
    target = run("--find", "music", pages=(page,))
    assert [r["job_id"] for r in target["results"]] == ["4567"]
    assert target["meta"]["partial"] and target["meta"]["skipped_count"] == 0
    assert target["meta"]["field_issues"][0]["job_id"] == "4567"
    assert run("--id", "4567", pages=(page, DETAIL))["results"][0]["schedule"] == "Full time"
    assert run("--keyword", "on site", pages=(page,))["results"] == target["results"]
    assert run("--keyword", "unlisted", pages=(page,))["error"]["code"] == 6
    assert run("--find", "unlisted", pages=(page,))["error"]["code"] == 2
    assert [r["job_id"] for r in run("--keyword", "Pūkenga")["results"]] == ["1234"]


def check_phone():
    for phone in ("04‑123‑4567", "+64 21 123 4567", "04&nbsp;123&nbsp;4567"):
        assert "4567" not in cli.summary("Call " + phone)


def check_empty():
    empty = json.loads((ROOT / "tests/fixtures/empty-wellington.json").read_text())
    item, = empty["items"]
    for bad in (dict(empty, error="offline"), dict(empty, hasMore=True), dict(empty, items=[]),
                dict(empty, links=[{"rel": "next"}]), feed(dict(item, Keyword="zzqxwkplm")),
                feed(dict(item, locationsFacet=[{"TotalCount": 1}]))):
        with patch.object(cli, "read_source", return_value=bad):
            assert cli.lookup(["wellington"])["error"]["code"] == 6
    for flags in (["--json"], []):
        args = ["wellington"] + flags
        with patch.object(cli, "read_source", return_value=empty), redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


def check_redirects():
    body = (ROOT / "tests/fixtures/empty-waikato.json").read_bytes()

    def read(destination, payload=body):
        def reply(url, **kwargs):
            return payload, "application/json", destination(url)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            data = cli.lookup(["waikato"], DAY)
        return data.get("error", {}).get("code", 0)

    def equivalent(url):
        path, query = url.split("?")
        return path + "/?" + "&".join(reversed(query.split("&")))

    damaged = json.dumps(feed(LIST)).encode().replace(LIST["requisitionList"][1]["Title"].encode(), b"\xff")
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (damaged, "application/json", url)):
        result = cli.lookup(["wellington"], DAY)
    assert result["meta"]["partial"] and len(result["results"]) == 1
    assert read(equivalent) == 0
    assert read(lambda url: url.split("?")[0]) == 6
    assert read(lambda url: url.split("&")[0]) == 6
    assert read(lambda url: url, b"") == 6

    first, last = LIST["requisitionList"]
    pages = iter([feed(dict(LIST, Limit=1, Offset=n, requisitionList=[row]))
                  for n, row in enumerate((first, last))])

    def reset_offset(url, **kwargs):
        return json.dumps(next(pages)).encode(), "application/json", url.replace("offset=1", "offset=0")

    with patch.object(cli, "LIMIT", 1), patch.object(cli.nzfetch, "fetch_bytes", side_effect=reset_offset):
        assert cli.lookup(["wellington"], DAY)["error"]["code"] == 6


if __name__ == "__main__":
    check_optional_damage()
    check_phone()
    check_summaries()
    check_redirects()
    check_empty()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    tests()
    raise SystemExit(run_contract_test(ROOT))
