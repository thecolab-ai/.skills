#!/usr/bin/env python3
"""Offline tests of category, date, detail and partial listing handling."""
import json
from unittest.mock import patch

from smoke_test import ROOT, PAGE, SHOW, cli, fixture
from contract_test import audit_skill


def check(pages, expected, *args):
    with patch.object(cli, "fetch_text", side_effect=pages) as fetch:
        data = cli.lookup([*args, "--json"])
        assert data.get("error", {}).get("code", 0) == expected, data
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
        assert fetch.call_count == len(pages)
        return data


def checks():
    fixture()
    check([], 2, "--title", " ")
    check([], 2, "--show", "example", "--category", "music")
    check([PAGE], 2, "--category", "film")
    check([PAGE], 2, "--title", "absent")
    check([PAGE], 2, "--show", "../../")
    assert len(check([PAGE], 0, "--title", "example")["results"]) == 2
    assert check([PAGE], 0, "--category", "MUSIC")["results"][0]["slug"] == "example"
    hyphen = [p.replace("/shows/example", "/shows/one-two") for p in (PAGE, SHOW)]
    assert check(hyphen, 0, "--show", "one-two")["results"][0]["slug"] == "one-two"
    assert len(check([PAGE], 0, "--title", "éxample")["results"]) == 2
    args = ("--show", "example")
    assert not check([PAGE, SHOW], 0, *args)["meta"]["partial"]
    # Drupal can advertise an HTTP canonical on a page delivered over HTTPS.
    legacy = [p.replace('href="https://', 'href="http://') for p in (PAGE, SHOW)]
    assert check(legacy, 0, *args)["results"][0]["url"] == cli.URL + "/example"
    check([legacy[0].replace('/shows"', '/shows/today"', 1)], 6)
    check([legacy[0].replace("</html>", f'<link rel="canonical" href="{cli.URL}/today"></html>')], 6)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "", cli.URL.replace("https:", "http:"))):
        assert cli.lookup([])["error"]["code"] == 6
    assert str(cli.bounds("08 Apr - 02 May 2027")[0]) == "2027-04-08"
    for old, new in (("11-21", "22-21"), ("11-21", "31"), ("11-21", "Sunday 21-31"),
                     ("slat__title", "new"), ("Theatre</div>", "</div>"),
                     ("node--view-mode-short-teaser", "other")):
        data = check([PAGE.replace(old, new, 1)], 0)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["results"][0]["slug"] == "another"
    for old, new in (("4pm", "5pm"), ("+13:00", "+12:00"), ("Sat", "Fri"),
                     ("16:00", "26:00"), ("2027-02", "2026-02"), ("meta__date-items", "renamed")):
        data = check([PAGE, SHOW.replace(old, new, 1)], 0, *args)
        assert data["meta"]["partial"] and len(data["results"][0]["times"]) == 1
    data = check([PAGE, SHOW.replace("$25", "<s>$25</s>")], 0, *args)
    assert data["meta"]["partial"] and data["results"][0]["price"] is None
    for field, term in (("price", "$25"), ("duration", "75 minutes")):
        malformed = SHOW.replace(term, f"<div>{term}</div>")
        data = check([PAGE, malformed], 0, *args)
        assert data["meta"]["partial"] and data["meta"]["skipped"] == [field]
        assert data["results"][0][field] is None and len(data["results"][0]["times"]) == 2
    festival = SHOW.split('<div  class="meta__details">')[0] + "</html>"
    data = check([PAGE, festival], 0, *args)
    assert data["meta"]["partial"] and data["results"][0]["times"] is None
    check(['<link rel="alternate next" href="/more">' + PAGE], 6)
    # A teaser outside any li must not disappear as a verified filter miss.
    orphan = PAGE.replace('<li class=', '<article class=', 1).replace('</li>', '</article>', 1)
    check([orphan], 6, "--show", "example")
    for bad in ("", PAGE[:-15], PAGE.replace("</li>", "", 1), PAGE + '<a rel="next">More</a>',
                PAGE + "pager__next", PAGE.replace("slat__date", "date")):
        check([bad], 6)
    check([PAGE, SHOW.replace("Sample", "Other")], 6, *args)
    check([PAGE, cli.nzfetch.Blocked("403")], 4, *args)
    check([cli.nzfetch.FetchError("timeout")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
    assert check([limited], 4)["error"]["retry_after"] == "30"


def check_children():
    from contextlib import redirect_stdout
    import io

    parent = SHOW.split('<div  class="meta__details">')[0]
    card = ('<li><a href="/shows/another" class="field-group-link slat__link flex-row">'
            '<h3 class="slat__title h5">Another Example</h3>'
            '<div class="d-inline-block">May 04 2027</div></a></li>')
    bad = card.replace("another", "absent").replace("Another Example", "Missing")
    page = (parent + '<section><div class="events--child js-view"><ul>' + card + bad + '</ul></div></section>'
            '<ul>' + card + '</ul></html>')
    args = ("--show", "example")
    data = check([PAGE, page], 0, *args)
    row, = data["results"]
    child, = row["child_shows"]
    assert child["slug"] == "another" and child["start_date"] == "2027-05-04"
    assert row["times"] is None and data["meta"]["skipped_count"] == 2
    assert "Child show 2: Missing" in data["meta"]["skipped"]
    # A recommendation can share the section without belonging to the child list.
    outside = page.replace('<ul>' + card + bad + '</ul></div>', '</div><ul>' + card + '</ul>')
    data = check([PAGE, outside], 0, *args)
    assert "child_shows" not in data["results"][0]
    assert "Unverified child show list" in data["meta"]["skipped"]
    hidden = page.replace('<li>', '<li hidden>', 1)
    data = check([PAGE, hidden], 0, *args)
    assert "child_shows" not in data["results"][0] and data["meta"]["skipped_count"] == 3
    for changed in (card.replace("May 04", "May 05"), card.replace("Another", "Wrong"), card + card):
        d = check([PAGE, page.replace(card, changed, 1)], 0, *args)
        assert d["meta"]["skipped_count"] == 3
    d = check([PAGE, page.replace("</ul>", "", 1)], 0, *args)
    assert "Unverified child show list" in d["meta"]["skipped"]
    d = check([PAGE, page.replace("</li>", "", 1)], 0, *args)
    assert "Incomplete child show list" in d["meta"]["skipped"]
    check([PAGE, "<template>" + SHOW + "</template>"], 6, *args)
    with patch.object(cli, "fetch_text", side_effect=[PAGE, page]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(args) == 0
    assert "Listed show | Another Example" in out.getvalue()


def check_empty():
    import re
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    # The Today view has the same template, but is not the full programme.
    check([empty], 6)
    with patch.object(cli, "URL", cli.URL + "/today"):
        data = check([empty], 0)
        assert data["results"] == [] and "No shows listed" in data["meta"]["warning"]
        for bad in (empty.replace("Sorry", "Unavailable"), empty.replace('class="lead"', 'class="other"'),
                    empty.replace("</html>", '<a rel="next"></a></html>')):
            check([bad], 6)
    check([re.sub(r"<li\b.*?</li>", "", PAGE, flags=re.S)], 6)
    check([PAGE.replace("slat__title", "changed", 1)], 6, "--title", "absent")


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url + "/")
        assert cli.fetch_text(url) == "page"
        fetch.return_value = (b"page", "text/html", cli.URL + "/today")
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_children()
    check_redirects()
    check_empty()
    from datetime import datetime, timezone
    assert datetime(2026, 12, 31, 11, tzinfo=timezone.utc).astimezone(cli.NZ).date().isoformat() == "2027-01-01"
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
