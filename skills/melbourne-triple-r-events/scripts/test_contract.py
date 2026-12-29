#!/usr/bin/env python3
"""Test date, paging, venue and event integrity offline."""
import io
from contextlib import redirect_stdout
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, DAY, check_fixture
from contract_test import audit_skill

PAGE, DETAIL = SAMPLE["page"], SAMPLE["detail"]
EVENT = ["--event", "a-bizarro-nye"]


def invoke(*args, expected=0, pages=None, failure=None, day=DAY.isoformat()):
    with patch.object(cli, "fetch_text", side_effect=failure or pages or [PAGE, DETAIL]):
        result = cli.lookup([day, *args])
    assert result.get("error", {}).get("code", 0) == expected, result
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if expected or result["meta"]["total"]:
        assert bool(result["results"]) == (expected == 0)
    return result


def partial_cards():
    broken = PAGE.replace("31 December 2026 – 1 January 2027", "X")
    result = invoke(pages=[broken])
    assert [r["slug"] for r in result["results"]] == ["the-lost-girls--1"]
    meta = result["meta"]
    assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 2
    assert "a-bizarro-nye" in meta["skipped"][0] and meta["paging_finished"]
    invoke(*EVENT, pages=[broken], expected=6)
    invoke(pages=[broken.replace("Thursday, 31 December", "X")], expected=6)
    invoke(pages=[PAGE.replace("Thursday, 31 December", "Wednesday, 30 December")], expected=6)
    invoke(pages=[PAGE.replace("1 January 2027", "30 December 2026")], expected=6)
    invoke(pages=[broken.replace("hide-from-all", "changed", 1)], expected=6)
    invoke(pages=[broken.replace("a-bizarro-nye", "the-lost-girls--1")], expected=6)


def unexpected_next():
    empty = SAMPLE["empty_page"].replace("2027-06-08", DAY.isoformat())
    for tag in ("<link rel=next href='?page=2'>", "<a rel='alternate next' href='?page=2'>Next</a>",
                '<LINK REL = "NeXt  alternate" href="?page=2">'):
        for page in (PAGE, empty):
            invoke(pages=[page.replace("</html>", tag + "</html>")], expected=6)
    invoke(pages=[PAGE.replace("</html>", '<a rel="nextdoor"></a></html>')])


def two_pages():
    prefix, cards = PAGE.split('<div class="hide-from-all"', 1)
    card = '<div class="hide-from-all"' + cards.split('<div class="hide-from-all"')[0]
    nav = '<nav class="pagination-nav"><a class="pagination__anchor--current" href="/events?date=2026-12-31&amp;page='
    page1 = prefix + "".join(card.replace("a-bizarro-nye", f"show-{i}") for i in range(40))
    full = page1 + "</html>"
    empty = SAMPLE["empty_page"].replace("2027-06-08", DAY.isoformat())
    url = cli.URL + "?date=" + DAY.isoformat()
    for target, code in ((url, 6), (cli.URL + "?page=2&date=" + DAY.isoformat(), 0)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                (full.encode(), "text/html", url), (empty.encode(), "text/html", target)]):
            assert cli.lookup([DAY.isoformat()]).get("error", {}).get("code", 0) == code
    meta = invoke(pages=[full, empty])["meta"]
    assert meta["pages"] == 1 and meta["returned"] == meta["total"] == 40 and meta["paging_finished"]
    date_label = "31 December 2026 – 1 January 2027"
    partial = full.replace(date_label, "X", 1)
    meta = invoke(pages=[partial, empty])["meta"]
    assert meta["returned"] == 39 and meta["total"] == 40 and meta["partial"]
    invoke(pages=[partial, empty.replace("</html>", "<link rel=next></html>")], expected=6)
    for unclear in (PAGE, SAMPLE["empty_page"], prefix + "</html>", empty.replace("Sorry", "Changed")):
        invoke(pages=[full, unclear], expected=6)
    page1 += nav + '1">1</a><a href="/events?date=2026-12-31&amp;page=2" rel="next">Next</a></nav></html>'
    page2 = PAGE.replace("</html>", nav + '2">2</a></nav></html>')
    meta = invoke("--venue", "northcote", pages=[page1, page2])["meta"]
    assert meta["pages"] == 2 and meta["returned"] == 1 and meta["total"] == 42
    meta = invoke(pages=[page1.replace(date_label, "X", 1), page2])["meta"]
    assert meta["pages"] == 2 and meta["returned"] == 41 and meta["total"] == 42 and meta["partial"]
    invoke(pages=[page1, page2.replace("</html>", "<link rel=next></html>")], expected=6)
    third = '<a href="/events?date=2026-12-31&amp;page=3">3</a>'
    invoke(pages=[page1.replace("</nav>", third + "</nav>"), page2], expected=6)
    invoke(pages=[page1, page1], expected=6)
    invoke(pages=[page1, empty], expected=6)
    invoke(pages=[page1, page2.replace("a-bizarro-nye", "show-1")], expected=6)


def range_endpoints():
    # A bare day inherits the month and year printed at the end of the range.
    invoke(pages=[PAGE.replace("31 December 2026 – 1 January 2027", "1 – 2 January 2027")], expected=6)
    # A changed range can still include the requested date.
    for original, changed in (("31 December 2026", "30 December 2026"),
                              ("1 January 2027", "2 January 2027"),
                              ("1 January 2027", "1 January 2028")):
        invoke(*EVENT, pages=[PAGE, DETAIL.replace(original, changed)], expected=6)

    for label, start in (("30 – 31 December", "30 December 2026"),
                         ("12 November – 31 December", "12 November 2026")):
        page = PAGE.replace("31 December 2026 – 1 January 2027", label)
        detail = DETAIL.replace("31 December 2026", start).replace("1 January 2027", "31 December 2026")
        invoke(*EVENT, pages=[page, detail])
        invoke(*EVENT, pages=[page, detail.replace(start, "1 November 2026")], expected=6)


def single_day_years():
    page, detail = SAMPLE["single_page"], SAMPLE["single_detail"]
    event = ["--event", "the-cool-off-nyd-soulful-recovery-session"]
    day = "2027-01-01"
    invoke(day=day, pages=[page.replace("January 2027", "January 2026")], expected=6)
    wrong_year = detail.replace("January 2027", "January 2026")
    invoke(*event, day=day, pages=[page, wrong_year], expected=6)
    short_page = page.replace("January 2027", "January")
    invoke(*event, day=day, pages=[short_page, detail.replace("January 2027", "January")])
    invoke(*event, day=day, pages=[short_page, wrong_year], expected=6)


def check_card_filters_and_links():
    page = PAGE.replace("Gig Guide", "Arts Diary", 1)
    result = invoke("--calendar", "Ārts–Diary", "--title", "Bizarro", pages=[page])
    assert [r["slug"] for r in result["results"]] == ["a-bizarro-nye"]
    invoke("--calendar", " ’ ", expected=2)
    invoke("--calendar", "Community", expected=2)
    for old, new, skipped in (
            ('class="card__title"', 'class="other"', "a-bizarro-nye"),
            ('class="card__anchor"', 'class="other"', "a-bizarro-nye"),
            ('href="/events/a-bizarro-nye"', 'href="/elsewhere"', "Page 1 card 1")):
        broken = page.replace(old, new, 1)
        result = invoke(pages=[broken])
        assert [r["slug"] for r in result["results"]] == ["the-lost-girls--1"]
        assert result["meta"]["skipped"] == [skipped] and result["meta"]["skipped_count"] == 1
        invoke("--calendar", "Arts", pages=[broken], expected=6)
        # A broken heading must not mask a printed range outside the calendar day.
        conflict = broken.replace("31 December 2026 – 1 January 2027", "1 January 2027 – 2 January 2027")
        invoke(pages=[conflict], expected=6)
        invoke(pages=[conflict.replace("<h1 ", "<h2 ", 1).replace("</h1>", "</h2>", 1)], expected=6)
    invoke(pages=[PAGE.replace('<div class="card__text">', "", 1)], expected=6)
    invoke(pages=[PAGE.replace('class="card__title"', 'class="card__title" class="card__title"', 1)], expected=6)


if __name__ == "__main__":
    check_card_filters_and_links()
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    check_fixture()
    single_day_years()
    range_endpoints()
    partial_cards()
    unexpected_next()
    empty = SAMPLE["empty_page"]
    day = "2027-06-08"
    url = cli.URL + "?date=" + day
    for target in (cli.URL, url + "&page=2", url.replace("2027", "2029")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", target)):
            assert cli.lookup([day])["error"]["code"] == 6
    for flags in (["--json"], []):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
                empty.encode(), "text/html", url.replace("?", "/?"))), redirect_stdout(io.StringIO()) as out:
            assert cli.main([day, *flags]) == 0, out.getvalue()
        assert "No events listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    for invalid in (empty.replace("</html>", "Failed to load events</html>"),
                    empty.replace("Sorry", "Changed"), empty.replace("Show all events", "Maintenance"),
                    empty.replace("<div", "<!--<div").replace("</div>", "</div>-->"),
                    empty.replace("</html>", "<p>Unavailable</p></html>"), empty.replace("</html>", ""),
                    empty.replace("</html>", '<div class="card__text"></div></html>'),
                    empty.replace("</html>", '<a rel="next"></a></html>')):
        invoke(day=day, pages=[invalid], expected=6)
    two_pages()
    assert invoke(*EVENT)["results"][0]["where"].startswith("Dr Morse")
    assert invoke("--title", "lost")["meta"]["returned"] == 1
    invoke(day="2026-02-29", expected=2)
    invoke("--title", " ", expected=2)
    invoke("--venue", "unknown", expected=2)
    invoke("--event", "missing", expected=2)
    for old in ("2026-12-31", "Thursday", "card__title", "</html>"):
        invoke(pages=[PAGE.replace(old, "missing")], expected=6)
    for old in ("When", "Dr Morse", "A BIZARRO NYE!", "1 January 2027"):
        invoke(*EVENT, pages=[PAGE, DETAIL.replace(old, "missing")], expected=6)
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    rate = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="25"))
    assert rate["error"]["retry_after"] == "25"
    print(json.dumps(report))
