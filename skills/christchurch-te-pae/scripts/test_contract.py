#!/usr/bin/env python3
"""Offline event and paging checks."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, SITE, NOW, check_fixture
from contract_test import audit_skill

END = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())


def invoke(*args, expected=0, pages=(SAMPLE, END), site=SITE, now=NOW):
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli, "read_text", return_value=site), \
            patch.object(cli, "read_json", side_effect=pages), patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = now
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected and "status" not in data, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith("https://" + cli.HOST)
    if expected:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    check_fixture()
    data = invoke("--category", "conference", "--date", "2025-01-31")
    assert data["meta"]["source_url"].endswith("category=event-type-1")
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == 1
    other = deepcopy(SAMPLE)
    other["data"][0]["limit"] = 1
    more = json.loads(json.dumps(other).replace("Test", "Next"))
    with patch.object(cli, "LIMIT", 1):
        data = invoke("--find", "NEXT", pages=[other, more, END])
        assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
        assert data["results"][0]["title"] == "Next & Sample"
        invoke(expected=6, pages=[other, other])
    for args in (("--date", "2024-12-17"), ("--date", "2025-02-31"), ("--category", "bad"), ("--find", "absent")):
        invoke(*args, expected=2)
    assert "Old calendar" in invoke(now=datetime(2026, 1, 1))["meta"]["warning"]
    invoke(expected=6, site=SITE.replace("Public Event", "Other"))
    for pages in ([{}], [SAMPLE, SAMPLE], [other, END], [{"data": [None]}, END]):
        invoke(expected=6, pages=pages)
    for old, new in (("2024", "2026"), ("Jan", "Feb"), ("https:", "javascript:"), ("h6", "h3"), ("&amp;", "and")):
        bad = deepcopy(SAMPLE)
        item = bad["data"][0]
        item["html"] = item["html"].replace(old, new)
        invoke(expected=6, pages=[bad, END])
    invoke(expected=4, pages=[cli.nzfetch.Blocked("403")])
    invoke(expected=5, pages=[SAMPLE, cli.nzfetch.FetchError("timeout")])
    data = invoke(expected=4, pages=[cli.nzfetch.RateLimited("429", retry_after="60")])
    assert data["error"]["retry_after"] == "60"


def check_cards():
    data = invoke("--find", "Tēst and Sample")
    assert data["results"][0]["title"] == "Test & Sample"
    # "&" must not match the end of "Zealand".
    nz = deepcopy(SAMPLE)
    nz["data"][0]["title"] = "New Zealand"
    nz["data"][0]["html"] = nz["data"][0]["html"].replace("Test &amp; Sample", "New Zealand")
    invoke("--find", "&", expected=2, pages=[nz, END])
    invoke("--find", "land", pages=[nz, END])
    bad = {"title": "Bad card", "limit": 8, "html": "incomplete"}
    mixed = {"data": [bad, None, *SAMPLE["data"]]}
    partial = invoke(pages=[mixed, END])
    assert partial["meta"]["skipped"] == ["Bad card", "page 1 card 2"]
    assert partial["meta"]["skipped_count"] == 2 and partial["meta"]["partial"]
    assert partial["meta"]["total"] == 3 and partial["results"] == data["results"]
    invoke("--find", "Bad", expected=6, pages=[mixed, END])
    with patch.object(cli, "LIMIT", 1):
        more = deepcopy(SAMPLE)
        more["data"][0]["limit"] = 1
        assert invoke(pages=[{"data": [bad]}, more, END])["meta"]["pages_with_events"] == 2


def check_hours():
    event = deepcopy(SAMPLE)
    item = event["data"][0]
    item["html"] = item["html"].replace("example.org", cli.HOST)
    page = ("<html><title>Test &amp; Sample | Te Pae</title><h4>Opening Times</h4><p>18 December 2024 - 31 January 2025</p>"
            "<p>(closed Christmas Day)</p><p>Public Hours: 10am - 5pm</p><h4>Tickets</h4></html>")
    with patch.object(cli, "read_text", side_effect=[SITE, page]) as fetch, \
            patch.object(cli, "read_json", side_effect=[event, END]):
        row, = cli.lookup(day="2024-12-25", hours=True)["results"]
        assert fetch.call_args.args == (row["event_url"],)
        assert row["opening_times"].endswith("(closed Christmas Day) Public Hours: 10am - 5pm")
    with patch.object(cli, "read_text", side_effect=[SITE, page]), \
            patch.object(cli, "read_json", side_effect=[{"data": [None, item]}, END]), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--hours"]) == 0
        assert "Skipped 1 | page 1 card 1" in out.getvalue() and "closed Christmas Day" in out.getvalue()
    for broken in ("", page.replace("2025", "2026"), page.replace("Test", "Other"),
                   page.replace("Test", "Other").replace("</html>", "<footer>Test &amp; Sample</footer></html>"),
                   page.replace("10am - 5pm", ""),
                   page.replace("Public Hours", "Other"), page.replace("10am", "<del>10am</del>")):
        with patch.object(cli, "read_text", side_effect=[SITE, broken]), \
                patch.object(cli, "read_json", side_effect=[event, END]), redirect_stdout(io.StringIO()):
            assert cli.main(["--hours", "--json"]) == 6, broken
    with patch.object(cli, "read_text", side_effect=[SITE]) as fetch, \
            patch.object(cli, "read_json", side_effect=[SAMPLE, END]), redirect_stdout(io.StringIO()):
        assert cli.main(["--hours", "--json"]) == 2
        fetch.assert_called_once_with(cli.PAGE)


def check_empty():
    # The unfiltered HTML already displays the first batch of events.
    populated = SITE.replace("</html>", '<div class="event-block" data-index="1"></div></html>')
    invoke(expected=6, site=populated, pages=[END])
    for extra in ("<div class='event-block'></div>", "<link rel='next' href='?page=2'>",
                  "<p>Service unavailable</p>"):
        invoke(expected=6, site=SITE.replace("</html>", extra + "</html>"), pages=[END])
    invoke("--category", "conference", site=populated, pages=[END])
    empty = END
    invoke(expected=6, pages=[dict(END, next="2")])
    for flags in (["--json"], []):
        args = [] + flags
        with patch.object(cli, "read_text", return_value=SITE), patch.object(cli, "read_json", return_value=empty), redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


def check_duplicate_fields():
    # A second array must never silently erase the first one.
    url = cli.URL
    empty = json.dumps(END).encode()
    conflict = b'{"data":[{}],' + empty[1:]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(conflict, "application/json", url)):
        try:
            cli.read_json(url)
        except ValueError as exc:
            assert "Duplicate" in str(exc)
        else:
            raise AssertionError("Conflicting arrays accepted")


def check_redirects():
    url = cli.URL + "?page=2&category=all"
    body = json.dumps(END)
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (body.encode(), "application/json", cli.URL + "/?category=all&page=2")
        assert cli.read_json(url) == json.loads(body)
        fetch.return_value = (body.encode(), "application/json", cli.URL + "?category=all")
        try:
            cli.read_json(url)
        except ValueError as exc:
            assert "redirect" in str(exc).lower()
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_cards()
    check_hours()
    check_duplicate_fields()
    check_redirects()
    check_empty()
    import cli
    import nztime
    assert cli.NZ is nztime.NZ

    import cli
    assert cli.plain("Hawke’s Bāy–2026") == cli.plain("Hawkes Bay 2026")
    assert cli.plain(" \u200b’ ") == ""

    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("category IDs, card dates and links, page boundaries and network errors")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
