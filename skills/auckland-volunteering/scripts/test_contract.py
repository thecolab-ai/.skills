#!/usr/bin/env python3
"""Offline volunteer role, paging and error checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, BODY, fixture


def invoke(code, body=BODY, args=ARGS, error=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "fetch_text", return_value=body, side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == "Volunteering Auckland"
    assert payload["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check_search():
    fixture()
    card = BODY[BODY.index('<div class="row list">'):BODY.index("<select")]
    full = BODY.replace(card, "".join(card.replace("1234", str(i)) for i in range(1000, 1010)))
    meta = invoke(0, full)["meta"]
    assert meta["total"] == 10 and meta["paging_complete"] and meta["next_page"] is None
    blank = invoke(0, full.replace("Both/Flexible", "", 1))
    first = blank["results"][0]
    assert first["hours"] is None and "Hours unknown" in first["warning"] and "inconsistent" in first["warning"]
    assert blank["meta"]["returned"] == 10
    partial = invoke(0, full.replace("Sample event", "", 1))["meta"]
    assert partial["returned"] == 9 and partial["total"] == 10 and partial["paging_complete"]
    assert partial["partial"] and partial["skipped_count"] == 1 and "card 1" in partial["warning"]
    invoke(6, full.replace("</body>", '<a rel="next">Next</a></body>'))
    pager = ('<ul class="pagination flex-wrap" role="navigation">'
             '<li aria-current="page"><span class="page-link">1</span></li>'
             '<li><a class="page-link" href="https://volunteeringauckland.org.nz/roles?type=2&amp;page=2">'
             '2</a></li><a class="page-link" href="https://volunteeringauckland.org.nz/roles?type=2&amp;page=2" '
             'rel="next">Next</a></ul>')
    paged = full.replace("</body>", pager + "</body>")
    assert invoke(0, paged)["meta"]["next_page"] == 2
    invoke(6, paged.replace("type=2&amp;", ""))
    invoke(6, paged.replace("type=2&amp;", "", 1))
    invoke(6, paged.replace('>2</a>', '>8</a>'))
    invoke(6, paged.replace('rel="next"', ""))

    fixed = invoke(0, BODY.replace("0207", "2027"))["results"][0]
    assert fixed["start"] == "2027-04-30" and fixed["end"] == "2027-05-02"
    old = invoke(0, BODY.replace("30 April 2027 to 2 May 0207", "3 May 2013"))
    assert "passed" in old["results"][0]["warning"]
    pager = ('<ul class="pagination flex-wrap" role="navigation">'
             '<li aria-current="page"><span class="page-link">2</span></li>'
             '<li><a class="page-link" href="https://volunteeringauckland.org.nz/roles?type=2&amp;page=1">'
             '1</a></li></ul>')
    second = BODY.replace("</body>", pager + "</body>")
    assert invoke(0, second, [*ARGS, "--page", "2"])["meta"]["total"] == 11
    for bad in ("", BODY[:-10], second, BODY.replace("hours=3", "hours=2"), BODY.replace("cat=13", "cat=1"),
                BODY.replace("excerpt", "changed"), BODY.replace("Event", "Ongoing"),
                BODY.replace('class="meta"', 'class="info"'), BODY.replace('value="2"', 'value="1"')):
        invoke(6, bad)
    for args in (["--type", "bad"], ["--category", "missing"], ["--page", "0"]):
        invoke(2, args=args)
    invoke(6, BODY.replace("<h3>All Volunteer Roles:</h3>", "<h4>No roles available</h4>"))
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


def check_empty():
    empty = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
    args = ["--category", "Animal Care", "--type", "Project"]
    data = invoke(0, empty, args)
    assert data["results"] == [] and data["meta"]["total"] == 0
    assert "None listed" in data["meta"]["warning"]
    invoke(2, empty, [*args, "--page", "2"])
    # Beyond the last page, the live site keeps links to earlier pages above the message.
    pager = ('<ul class="pagination flex-wrap" role="navigation">'
             '<li><a class="page-link" href="https://volunteeringauckland.org.nz/roles?cat=3&amp;type=4&amp;page=1" '
             'rel="prev" aria-label="&laquo; Previous">&lsaquo;</a></li>'
             '<li><a class="page-link" href="https://volunteeringauckland.org.nz/roles?cat=3&amp;type=4&amp;page=1">'
             '1</a></li><li class="page-item disabled" aria-disabled="true" aria-label="Next &raquo;">'
             '<span class="page-link" aria-hidden="true">&rsaquo;</span></li></ul>')
    beyond = empty.replace('</h3>', '</h3>' + pager)
    invoke(2, beyond, [*args, "--page", "2"])
    invoke(6, beyond, args)
    for bad in (beyond.replace('rel="prev"', 'rel="next"'), beyond.replace("cat=3&amp;", ""),
                beyond.replace('>1</a>', '>2</a>')):
        invoke(6, bad, [*args, "--page", "2"])
    maintenance = (Path(__file__).parents[1] / "tests/fixtures/empty-event.html").read_text()
    invoke(0, maintenance, ["--category", "Trades & Maintenance", "--type", "Event"])
    invoke(6, '<link rel="alternate next" href="/more">' + empty, args)
    invoke(6, empty, ARGS)
    for bad in (empty.replace("No roles available", "Service unavailable"),
                empty.replace("Animal Care Volunteer", "All Volunteer"),
                empty.replace("</body>", "Unavailable</body>"),
                empty.replace("</html>", "<a rel='next'>Next</a></html>"),
                empty.replace("<h4>", "<!--<h4>").replace("</h4>", "</h4>-->")):
        invoke(6, bad, args)


def check_hours():
    options = ('<select class="form-control" name="hours"><option value="3">Any Hours</option>'
               '<option value="1">Working Hours</option>'
               '<option value="2" selected="selected">Evenings/Weekends</option></select>')
    args = [*ARGS, "--hours", "“Evenings/Weekends”"]
    body = BODY.replace("</body>", options + "</body>")
    data = invoke(0, body, args)
    assert data["meta"]["hours"] == "Evenings/Weekends" and "hours=2" in data["meta"]["source_url"]
    assert data["results"][0]["hours"] == "Both/Flexible"
    working = body.replace('hours=3">Both/Flexible', 'hours=1">Working Hours')
    invoke(6, working, args)
    invoke(6, BODY, args)
    invoke(6, body, ARGS)
    default = body.replace(options, options.replace(' selected="selected"', ""))
    invoke(0, default, ARGS)
    invoke(6, default, args)
    invoke(6, default.replace("Any Hours", "Unknown"), ARGS)
    any_hours = default.replace('value="3"', 'value="3" selected="selected"')
    assert invoke(0, any_hours, [*ARGS, "--hours", "Any Hours"])["meta"]["hours"] == "Any Hours"
    with patch.object(cli, "fetch_text", return_value=body), redirect_stdout(io.StringIO()) as out:
        assert cli.main(args) == 0
        assert "Evenings/Weekends (includes flexible roles)" in out.getvalue()
    invoke(6, BODY + "</html>")
    invoke(6, body.replace("Evenings/Weekends", "Other"), args)
    # A second selected option can override the requested one in a single-select.
    conflicting = body.replace(
        'Evenings/Weekends</option>', 'Evenings/Weekends</option><option value="1" selected>Working Hours</option>')
    invoke(6, conflicting, args)
    invoke(6, body.replace('Event</option>', 'Event</option><option value="1" selected>Ongoing</option>'), args)
    invoke(2, body, ["--hours", "unknown"])
    empty = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
    filters = ["--category", "Animal Care", "--type", "Project", "--hours", "Working Hours"]
    invoke(6, empty.replace("</body>", options + "</body>"), filters)
    selected = options.replace('value="2" selected="selected"', 'value="2"').replace(
        'value="1"', 'value="1" selected="selected"')
    assert invoke(0, empty.replace("</body>", selected + "</body>"), filters)["meta"]["total"] == 0
    assert invoke(0, working.replace(options, selected), [*ARGS, "--hours", "Working Hours"])["results"]
    invoke(6, body.replace("All Volunteer Roles:", "IT Volunteer Roles:"), args)


def check_odd_card():
    card = BODY[BODY.index('<div class="row list">'):BODY.index("<select")]
    for odd in (card.replace("excerpt", "missing"), card.replace("Both/Flexible", "�")):
        data = invoke(0, BODY.replace(card, odd + card.replace("1234", "4321")))
        assert [r["id"] for r in data["results"]] == ["4321"]
        assert data["meta"]["skipped_count"] == 1 and "Sample event" in data["meta"]["skipped"][0]


def check_interstitial():
    for message in ("<h1>Service unavailable</h1>", "<h1><span>Service</span> unavailable</h1>",
                    "<h1>Service unavailable", '<meta http-equiv="refresh" content="0">'):
        page = BODY.replace("<html>", "<html>" + message)
        invoke(6, body=page)


def check_redirects():
    url = cli.URL + "?cat=3&type=4&page=1"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", cli.URL + "?page=1&type=4&cat=3")
        assert cli.fetch_text(url) == "page"
        fetch.return_value = (b"page", "text/html", cli.URL + "?page=1")
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_hours()
    check_odd_card()
    check_interstitial()
    check_redirects()
    check_empty()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_search()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
