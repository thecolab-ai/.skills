#!/usr/bin/env python3
"""Offline checks with a trimmed grant listing."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "tests/fixtures/list.html").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 23, 10, 30, tzinfo=timezone.utc)


def invoke(code, *args, text=HTML, failure=None):
    out = io.StringIO()
    with patch.object(cli, "read_text", return_value=text, side_effect=failure), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = NOW
        assert cli.main(["--json", *args]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke(0, "--find", "ORGANISATIONS")
    assert data["meta"]["latest_data"] is None and data["meta"]["paging_complete"]
    assert data["results"][0]["card_date"] == "2026-12-09"
    assert data["results"][0]["description"] is None
    desc = '<div class="content show-for-large"><p>Dance &amp; music.</p><p>Up to $500.</p></div>'
    described = HTML.replace("</h2>", "</h2>" + desc)
    assert invoke(0, text=described)["results"][0]["description"] == "Dance & music. Up to $500."
    invoke(2, "--find", "Dance", text=described)
    soon = HTML.replace('value="open"', 'value="opening_soon"').replace(">Open<", ">Opening soon<")
    soon = soon.replace("Open Dec 09 2026", "Opening Soon Jan 18 2027")
    assert invoke(0, "--availability", "opening-soon", text=soon)["results"][0]["card_date"] == "2027-01-18"
    stale = invoke(0, "--availability", "opening-soon", text=soon.replace("2027", "2026"))
    assert "have passed" in stale["meta"]["notice"]
    assert stale["results"][0]["title"] in stale["meta"]["notice"]
    begin, cards = HTML.split('<div class="card-list">')
    card, end = cards.split('<div class="paginator-container-nav">')
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    args = ["--availability", "closing-soon"]
    data = invoke(0, *args, text=empty)
    assert data["results"] == [] and "No opportunities listed" in data["meta"]["notice"]
    with patch.object(cli, "read_text", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main(args) == 0
    assert "No opportunities listed" in out.getvalue()
    invoke(6, *args, text=empty.replace('value="closed"', 'value="closed" selected'))
    invoke(6, *args, text=empty.replace('name="availability"', 'data-name="availability"'))
    invoke(6, *args, text=empty.replace('<div class="view-results">', '<p>Unable to load results</p><div class="view-results">'))
    invoke(6, text=empty)
    invoke(6, *args, text=empty.replace('value="open"', 'value="open" selected="selected"'))
    invoke(6, *args, text=empty.replace("</html>", '<a href="?page=1">More</a></html>'))
    invoke(6, text=begin + '</div><div class="paginator-container-nav">' + end)
    invoke(6, text=HTML.replace('<div class="view-results">', '').replace(
        '<div class="paginator-container-nav">', '<div class="view-results"></div><div class="paginator-container-nav">'))
    invoke(6, *args, text=empty.replace("</html>", "<a rel='next'>Next</a></html>"))
    invoke(6, *args, text=empty.replace("<h2>No results found</h2>", "<!--<h2>No results found</h2>-->Unavailable"))
    invoke(6, *args, text=empty.replace("</html>", "<p>Service unavailable</p></html>"))
    first = begin + "".join('<div class="card-list">' + card.replace("organisations", "name-" + str(i))
                            for i in range(10))
    nav = ('<ul><li class="active"><a href="?availability=open&amp;page=0" title="1">1</a></li>'
           '<li><a href="?availability=open&amp;page=1" title="2">2</a></li></ul>'
           '<a title="next page" href="?availability=open&amp;page=1">Next</a>')
    first += '<div class="paginator-container-nav">' + end.replace("<ul></ul>", nav)
    last = HTML.replace("<ul></ul>", '<a title="previous page" href="?availability=open&amp;page=0">Back</a>'
                        '<ul><li class="active"><a href="?availability=open&amp;page=1" title="2">2</a></li></ul>')
    assert invoke(0, failure=[first, last])["meta"]["total"] == 11
    for broken in ("date", "card-list-date", "�", "<s>Open Dec 09 2026</s>"):
        bad = (first.replace('class="card-list-date"', 'class="other"', 1) if broken == "card-list-date"
               else first.replace("Open Dec 09 2026", broken, 1))
        partial = invoke(0, failure=[bad, last])
        m = partial["meta"]
        assert m["total"] == 11 and m["returned"] == 10 and m["partial"] and m["skipped_count"] == 1
        assert m["skipped"] == ["Page 1 card 1 (Arts Projects for Organisations)"]
        assert partial["results"][-1]["url"].endswith("organisations")
        invoke(6, "--find", "absent", failure=[bad, last])
    damaged = first.replace("Arts Projects for Organisations", "", 1)
    assert invoke(0, failure=[damaged, last])["meta"]["skipped"] == ["Page 1 card 1"]
    # A shifted page is still a duplicate when the first copy lacks a title.
    invoke(6, failure=[damaged, last.replace("organisations", "name-0")])
    lost_next = first.split('<a title="next page"')[0].replace('page=1" title="2"', 'page=1"') + '</div></html>'
    invoke(6, text=lost_next)
    withdrawn = described.replace("$500", "<del>$500</del>")
    assert invoke(0, text=withdrawn)["results"] == invoke(0)["results"]
    with patch.object(cli, "read_text", side_effect=[damaged, last.replace("</h2>", "</h2>" + desc)]), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = NOW
        assert cli.main([]) == 0
    assert "Skipped 1 | Page 1 card 1" in out.getvalue() and "Dance & music. Up to $500." in out.getvalue()
    invoke(6, text=HTML.replace("</html>", "<p>Unable to load results</p></html>"))
    invoke(6, failure=[first, empty.replace("closing_soon", "open")])
    invoke(6, failure=[first, first])
    invoke(6, failure=[first, last.replace("organisations", "name-0")])
    invoke(5, failure=[first, cli.nzfetch.FetchError("timeout")])


def errors():
    invoke(2, "--find", "unknown")
    invoke(2, "--availability", "unknown")
    invoke(2, "--find", " ")
    invoke(2, "--page", "2")
    for broken in ("", HTML[:-12], HTML + HTML, HTML.replace("Dec", "???"),
                   HTML.replace("card-list-date", "date"), HTML.replace("2026", "2027"),
                   HTML.replace("Open", "Closed"), HTML + '<a rel="next">Next</a>'):
        invoke(6, text=broken)
    invoke(4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


def check_redirects():
    url = cli.URL + "?availability=open&page=1"
    body = HTML
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (body.encode(), "text/html", cli.URL + "/?page=1&availability=open")
        assert cli.read_text(url) == body
        fetch.return_value = (body.encode(), "text/html", cli.URL + "?page=1")
        try:
            cli.read_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc).lower()
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixture()
    errors()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
