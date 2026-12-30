#!/usr/bin/env python3
"""Offline checks with a trimmed decision from © NZ On Air."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/tvnz.html").read_text(encoding="utf-8")


def invoke(code, response, *args, term="TVNZ", final=None):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.side_effect = lambda url, **kw: (response.encode(), "text/html", final or url)
        exit_code = cli.main(["search", term, "--json", *args])
    data = json.loads(out.getvalue())
    assert code == exit_code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["publisher"] == "NZ On Air"
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke(0, SAMPLE)
    row, = data["results"]
    assert row["month"] == "2010-08" and row["amount_nzd"] == 408947
    assert row["production_company"] == "Television New Zealand"
    assert row["subtype"] == "TV Captioning & Audio Description" and row["platform"] is None
    assert data["meta"]["complete"] and data["meta"]["total"] == 1


def optional_dates():
    date = "<div><dt>Date:</dt><dd>Aug 2010</dd></div>"
    undated = SAMPLE.replace(date, "")
    for page in (undated, SAMPLE.replace("Aug 2010", "")):
        data = invoke(0, page)
        row, = data["results"]
        assert row["month"] is None and row["future_dated"] is None
        assert row["amount_nzd"] == 408947 and "latest_data" not in data["meta"]
        assert data["meta"]["complete"] and not data["meta"]["partial"]

    marker = '<div class="search-page__result search-page__result--decision">'
    prefix, card = SAMPLE.split(marker)
    card = marker + card.split("</details>")[0] + "</details></div>"
    other = card.replace("Tvnz Audio", "Other Audio").replace(date, "")
    older = card.replace("2010", "2008")
    prefix = prefix.replace(">1</strong> decision", ">3</strong> decisions")
    for cards in (other + card + older, card + other + older, card + older + other):
        data = invoke(0, prefix + cards + "</div></main>")
        assert data["meta"]["latest_data"] == "2010-08" and data["meta"]["returned"] == 3
    invoke(6, prefix + older + other + card + "</div></main>")
    for damaged in (card.replace("Aug 2010", "Aug"), card.replace("$408,947", ""),
                    card.replace("Discoverability", ""), card.replace("2010/2011", "\ufffd")):
        data = invoke(0, prefix + other + damaged + older + "</div></main>")
        meta = data["meta"]
        assert meta["partial"] and not meta["complete"] and meta["skipped_count"] == 1
        assert meta["returned"] == 2 and meta["total"] == 3 and meta["latest_data"] == "2008-08"
        assert meta["skipped"][0]["position"] == 2
        if "\ufffd" in damaged:
            assert meta["skipped"][0]["title"] is None


def search_variants():
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    for original, matched in [("Sione’s", "Sione's"), ("Reo Maori Editor", "Reo Māori Editor"),
                              ("Te Rōpū", "te ropu"), ("North—South", "North South")]:
        def fetch(url, **kw):
            if url == cli.search_url(original, 1):
                page = empty.replace("qxzvbnmzzq", original)
            else:
                assert url == cli.search_url(matched, 1)
                page = SAMPLE.replace("TVNZ", matched)
            return page.encode(), "text/html", url

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch) as get:
            result = cli.lookup(["search", original])
        meta = result["meta"]
        assert get.call_count == 2 and len(result["results"]) == meta["total"] == 1
        assert meta["queries_tried"] == [original, matched] and meta["search_query"] == matched
        assert meta["source_url"] == cli.search_url(matched, 1)

    direct = invoke(0, SAMPLE.replace("TVNZ", "Reo Māori"), term="Reo Māori")
    assert direct["meta"]["queries_tried"] == ["Reo Māori"]
    assert direct["meta"]["alternate_queries"] == ["reo maori"]
    assert invoke(0, SAMPLE.replace("TVNZ", "Maori"), term="Maori")["meta"]["alternate_queries"] == ["Māori"]
    invoke(2, SAMPLE, term="  ")
    # A fallback must verify its own query and cannot hide upstream failures.
    first = empty.replace("qxzvbnmzzq", "Māori")
    invoke(6, first, term="Māori")
    second = empty.replace("qxzvbnmzzq", "maori")
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            (first.encode(), "text/html", cli.search_url("Māori", 1)),
            (second.encode(), "text/html", cli.search_url("maori", 1))]):
        data = cli.lookup(["search", "Māori"])
        assert data["meta"]["queries_tried"] == ["Māori", "maori"]
        assert data["meta"]["total"] == 0 and not data["results"]
    for failure, code in [(cli.nzfetch.FetchError("down"), 5), (cli.nzfetch.Blocked("403"), 4)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                (first.encode(), "text/html", cli.search_url("Māori", 1)), failure]):
            assert cli.lookup(["search", "Māori"])["error"]["code"] == code
    assert cli.plain("Hawke’s Bāy–2026") == cli.plain("Hawkes Bay 2026")


def symbol_queries():
    # The source accepts symbol searches, but different symbols can yield identical results.
    for query in ("&", "+", "’ —"):
        page = SAMPLE.replace("TVNZ", query.replace("&", "&amp;"))
        data = invoke(0, page, term=query)
        assert data["meta"]["queries_tried"] == [query]
        assert "literal" in data["meta"]["note"]
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    assert invoke(0, empty.replace("qxzvbnmzzq", "..."), term="...")["results"] == []


def synopsis_paragraph():
    detail = "<dt>Synopsis:</dt><dd><p>No results found for 'X'</p></dd>"
    page = SAMPLE.replace("</details>", detail + "</details>")
    assert invoke(0, page)["results"][0]["synopsis"] == "No results found for 'X'"
    invoke(6, SAMPLE.replace("</main>", "<p>No results found for 'TVNZ'</p></main>"))


def extra_details():
    assert invoke(0, SAMPLE)["results"][0]["synopsis"] is None
    for field in ("Tvnz", "Discoverability"):
        invoke(6, SAMPLE.replace(field, "Bad&#xfffd;field"))
    description = "<dt>Synopsis:</dt><dd>A &amp; B: <em>No results found for</em> C</dd>"
    page = SAMPLE.replace("</details>", description + "</details>")
    assert invoke(0, page)["results"][0]["synopsis"] == "A & B: No results found for C"
    marker = '<div class="search-page__result search-page__result--decision">'
    prefix, card = page.split(marker)
    card = marker + card.split("</details>")[0] + "</details></div>"
    bad = card.replace("Tvnz Audio", "Damaged Audio").encode().replace(b"Discoverability", b"\xff")
    pair = prefix.replace(">1</strong> decision", ">2</strong> decisions").encode() + bad + card.encode() + b"</div></main>"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(pair, "text/html", cli.search_url("TVNZ", 1))):
        data = cli.lookup(["search", "TVNZ"])
        assert data["meta"]["skipped"] == [{"position": 1, "title": "Damaged Audio Description 2010/2011"}]
        assert data["meta"]["skipped_count"] == 1 and len(data["results"]) == 1
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["search", "TVNZ"]) == 0
        assert "Synopsis: A & B" in out.getvalue() and "Skipped 1" in out.getvalue()


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    optional_dates()
    search_variants()
    symbol_queries()
    synopsis_paragraph()
    extra_details()
    invoke(6, SAMPLE.replace("found for 'TVNZ'", "found for 'RNZ'"))
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (SAMPLE.encode(), "text/html", url)):
        assert cli.lookup(["search"])["error"]["code"] == 6
    platform = SAMPLE.replace("<dt>Date:", "<dt>Primary Platform:</dt><dd>TVNZ 2</dd></div><div><dt>Date:")
    assert invoke(0, platform)["results"][0]["platform"] == "TVNZ 2"
    assert invoke(0, SAMPLE.replace("2010", "2099"))["results"][0]["future_dated"]
    two = SAMPLE.replace(">1</strong> decision", ">21</strong> decisions").replace(
        "</main>", '<p class="pagination__info">Page <strong>2</strong> of <strong>2</strong></p></main>')
    meta = invoke(0, two, "--page", "2")["meta"]
    assert not meta["complete"] and meta["next_page"] is None and meta["source_url"].endswith("&p=2")
    invoke(6, two)
    # Live next link with the sample reduced to one decision per page.
    link = ('<a href="/search/?search_type=decisions&amp;ordering=-date&amp;q=music&amp;p=2"'
            ' class="pagination__item pagination__item--next-prev pagination__item--next" rel="next" aria-label="Next page">')
    first = two.replace("TVNZ", "music").replace(">21</strong>", ">2</strong>").replace(
        "Page <strong>2", "Page <strong>1").replace("</main>", link + "Next</a></main>")
    with patch.object(cli, "PAGE_SIZE", 1):
        assert invoke(0, first, term="music")["meta"]["next_page"] == 2
        invoke(6, first.replace("q=music&amp;", ""), term="music")
        invoke(6, first.replace("p=2", "p=1"), term="music")
        invoke(6, first.replace(link, ""), term="music")
    invoke(2, SAMPLE, "--page", "0")
    missing = cli.nzfetch.FetchError("HTTP 404")
    missing.status = 404
    invoke(2, missing, "--page", "3")
    missing.retry_after = "20"
    assert invoke(5, missing, "--page", "3")["error"]["retry_after"] == "20"
    invoke(2, SAMPLE, "--bogus")
    invoke(6, '<input name="q" value="TVNZ"><div class="search-page__results-wrapper">No results found for</main>')
    for old, new in (("TVNZ", "other"), ("$408,947", "$408,94"), ("Date:", "Year:"),
                     ("Aug 2010", "Aug"), ("</details>", ""), ("</main>", ""), ("Funding type", "Type")):
        invoke(6, SAMPLE.replace(old, new))
    invoke(4, cli.nzfetch.Blocked("blocked"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    print("[PASS] decisions, amounts, dates, pagination, missing fields and outages")
    return 0


def check_empty():
    term = "qxzvbnmzzq"
    notice = f"<p>No results found for '{term}'</p>"
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    invoke(2, empty, "--page", "2", term=term)
    for bad in ("<!--" + notice + "-->", notice + "Unavailable", notice + "<a rel='next'>Next</a>"):
        invoke(6, empty.replace(notice, bad), term=term)
    invoke(0, empty.replace(term, "pagination"), term="pagination")
    invoke(6, empty.replace("checked", ""), term=term)
    for message in ("Maintenance", "Something went wrong", "Service temporarily down", "Bad Gateway",
                    "An error occurred", "Temporarily offline", "Technical issues", "Service outage",
                    "Internal Server Error", "Gateway Timeout"):
        invoke(6, "<h1>" + message + "</h1>" + empty, term=term)
    for footer in ("<h2>Unexpected page</h2>", "<div>Search failed</div>"):
        invoke(6, empty.replace("</main>", '<div class="content-width">' + footer + '</div></main>'), term=term)
    footer = ('<div class="content-width"><div class="search-page__footer">'
              '<h2>Help</h2><p>More information</p><p>Contact</p></div></div>')
    invoke(0, empty.replace("</main>", footer + "</main>"), term=term)
    invoke(6, empty.replace("</main>", footer + "<h2>Unexpected panel</h2></main>"), term=term)
    invoke(6, "\ufffd" + empty, term=term)
    invoke(6, empty, term=term, final=cli.SOURCE)
    invoke(6, SAMPLE, final=cli.SOURCE + "&q=TVNZ&p=1")
    invoke(0, SAMPLE, final=cli.SOURCE + "&p=1&q=TVNZ&ordering=-date")
    invoke(6, SAMPLE.replace("result--decision", "other"))
    for flags in ([], ["--json"]):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (empty.encode(), "text/html", url)), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main(["search", term, *flags]) == 0, out.getvalue()
        assert "None listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


if __name__ == "__main__":
    check_empty()
    raise SystemExit(main())
