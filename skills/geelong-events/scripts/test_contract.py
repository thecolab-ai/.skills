#!/usr/bin/env python3
"""Check the council calendar offline."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture, fixture
from contract_test import run_contract_test


def link(index, title):
    rel = ' rel="next"' if title == "Go to next page" else ""
    return f'<a href="?search_api_fulltext=festival&amp;page={index}" title="{title}"{rel}></a>'


def check_paging():
    cards = "".join(SAMPLE["card"].format(number=n, venue="") for n in range(12))
    args = ("search", "festival", "--page", "2")
    links = (link(0, "Go to previous page") + link(1, "Current page")
             + link(2, "Go to next page") + link(2, "Go to last page"))
    page = SAMPLE["search"].format(cards=cards, links=links)
    result = fixture(page, *args)
    assert result["results"][0]["where"] is None
    meta = result["meta"]
    assert meta["pages"] == meta["next_page"] == 3 and meta["partial"] and meta["returned"] == 12
    assert not meta["paging_complete"] and meta["total"] is None
    last = SAMPLE["search"].format(cards=SAMPLE["card"].format(number=5, venue=""),
                                   links=link(0, "Go to previous page") + link(1, "Current page"))
    meta = fixture(last, *args)["meta"]
    assert meta["next_page"] is None and meta["paging_complete"] and meta["partial"]
    for bad in ("", page[:-10], page.replace("festival", "fete"),
                page.replace("views-row event-item", "other", 1), page.replace("event-location", "other")[:-7],
                page.replace("Go to next page", "Unknown")):
        assert fixture(bad, *args)["error"]["code"] == 6
    for bad, name in ((page.replace("sample-1", "sample-2", 1), "sample-2"),
                      (page.replace("event-node item", "unknown", 1), "sample-0"),
                      (page.replace("sample-1", "../x", 1), "Example festival"),
                      (page.replace("On Saturdays", "", 1), "sample-0")):
        result = fixture(bad, *args)
        m = result["meta"]
        assert m["returned"] == 11 and m["skipped_count"] == 1 and m["skipped"] == [name]
        assert m["next_page"] == 3 and name in m["note"]
    assert fixture(page.replace("On Saturdays", ""), *args)["error"]["code"] == 6
    conflict = page.replace("sample-0", "sample-1", 1).replace("On Saturdays", "On Mondays", 1)
    result = fixture(conflict, *args)
    assert result["meta"]["skipped"] == ["sample-1", "sample-1"]
    assert result["meta"]["returned"] == 10 and result["meta"]["next_page"] == 3
    assert all(row["slug"] != "sample-1" for row in result["results"])
    single = SAMPLE["search"].format(cards=cards.replace("On Saturdays", "", 1), links="")
    meta = fixture(single, "search", "“Fēstival”")["meta"]
    assert meta["partial"] and meta["returned"] == 11 and meta["total"] == 12
    assert cli.query(["search", "“Nēw–Year’s—Eve”"])[2] == "new years eve"
    literal = single.replace('value="festival"', 'value="catch-ups"')
    assert fixture(literal, "search", "catch-ups", "--literal")["meta"]["returned"] == 11
    assert fixture(SAMPLE["event"], "event", "sample-1", "--literal")["error"]["code"] == 2
    empty = SAMPLE["search"].format(cards="Your search has no results", links="")
    assert fixture(empty, "search", "festival")["error"]["code"] == 6


def check_events():
    tag = '<div class="field field--name-name field--type-string field__item">{}</div>'
    details = ("<ul><li>Adult $5</li><li>Child free</li></ul><h2>Contact</h2>Ignored"
               "<h2>Categories</h2>" + tag.format("Family &amp; kids") +
               "<h2> Facilities</h2>" + tag.format("Ramp") + tag.format("Seats"))
    page = SAMPLE["event"].replace("Cost</h2>", "Cost</h2>" + details)
    row = fixture(page, "event", "sample-1")["results"][0]
    assert row["cost"] == ["Adult $5", "Child free"] and row["categories"] == ["Family & kids"]
    assert row["facilities"] == ["Ramp", "Seats"] and "Ignored" not in str(row)
    with patch.object(cli, "fetch", return_value=page), redirect_stdout(StringIO()) as out:
        assert cli.main(["event", "sample-1"]) == 0
    assert all(value in out.getvalue() for value in ("Adult $5", "Family & kids", "Ramp"))
    missing = fixture(SAMPLE["event"], "event", "sample-1")["results"][0]
    assert missing["cost"] is missing["categories"] is missing["facilities"] is None
    for args in (["event", "../test"], ["search", " "], ["event", "a", "--page", "2"],
                 ["search", "ab", "--page", "0"]):
        assert fixture("", *args)["error"]["code"] == 2
    for bad in (SAMPLE["event"].replace("2026", "").replace("2027", ""),
                SAMPLE["event"].replace("When", "New heading"), SAMPLE["event"][:-10],
                SAMPLE["event"].replace("<h2> Cost</h2>", "")):
        assert fixture(bad, "event", "sample-1")["error"]["code"] == 6
    for error, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                        (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch", side_effect=error):
            result = cli.read(["event", "sample-1"])
        assert result["error"]["code"] == code and not result["results"]
        if isinstance(error, cli.nzfetch.RateLimited):
            assert result["error"]["retry_after"] == "30"


def check_empty_listing():
    import json

    empty = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
    panel = empty.splitlines()[1]
    term = "zzzqxyv987654"
    args = ["search", term]
    url = cli.BASE + "/?page=0&search_api_fulltext=" + term
    for flags in (["--json"], []):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", url)), \
                redirect_stdout(StringIO()) as out:
            assert cli.main(args + flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and "error" not in data
            assert data["meta"]["total"] == 0 and data["meta"]["paging_complete"]
        assert "listed" in out.getvalue().lower()
    assert fixture(empty.replace(term, "maintenance"), "search", "maintenance")["meta"]["total"] == 0
    assert fixture(empty.replace(term, "the hidden garden"), "search", "the hidden garden")["meta"]["total"] == 0
    # The read-aloud link also echoes the keyword in a URL attribute.
    for keyword in ("maintenancezzz", "unavailable", "views-row", "container-places"):
        echoed = ('<a href="?url=%3Fsearch_api_fulltext%3D' + keyword + '">Listen</a>'
                  + empty.replace(term, keyword.replace("-", " ")))
        assert fixture(echoed, "search", keyword)["meta"]["total"] == 0
        outage = echoed.replace("</html>", "<p>Site under maintenance</p></html>")
        assert fixture(outage, "search", keyword)["error"]["code"] == 6
    assert fixture(empty, *args, "--page", "2")["error"]["code"] == 2
    for bad in (empty.replace(panel, "<!--" + panel + "-->"), empty.replace(term, ""),
                empty.replace('type="text"', 'type="hidden"'),
                empty.replace('type="text"', "type='hidden'"),
                empty.replace('type="text"', 'style="display: none"'),
                empty.replace("</html>", "Internal server error</html>"),
                empty.replace(panel, "<template>" + panel + "</template>"),
                empty.replace("</html>", "<a rel='next'></a></html>"),
                empty.replace("</html>", "unavailable</html>"),
                empty.replace(panel, panel + SAMPLE["card"].format(number=5, venue=""))):
        assert fixture(bad, *args)["error"]["code"] == 6
    for final in (cli.BASE, url + "&page=1", url.replace(term, "other"), url.replace("events", "news")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", final)):
            assert cli.read(args)["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", url)):
        assert cli.read(args + ["--page", "2"])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(SAMPLE["event"].encode(), "text/html", cli.BASE)):
        assert cli.read(["event", "sample-1"])["error"]["code"] == 6


if __name__ == "__main__":
    check_empty_listing()
    check_fixture()
    check_paging()
    check_events()
    print("[PASS] listings, pagination, missing venues, schedules and failures")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
