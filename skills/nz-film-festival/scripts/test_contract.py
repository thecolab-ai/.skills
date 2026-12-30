#!/usr/bin/env python3
"""Check trimmed NZIFF archive pages offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
F = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
INDEX = F["header"] + F["card"] + "</html>"
DETAIL = F["show"] + '<script type="application/ld+json">' + json.dumps(F["movie"]) + "</script></html>"
SEARCH = ("search", "Love")
SHOW = ("show", "2017/archive-1/kiki-love-to-love")


def invoke(code, response, *args, final=None):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.side_effect = lambda url, **kw: (response.encode(), "text/html", final or url)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    row, = invoke(0, INDEX, *SEARCH)["results"]
    assert row["key"] == SHOW[1] and row["alternate_title"] == "Kiki, el amor se hace"
    detail = invoke(0, DETAIL, *SHOW)
    film, = detail["results"]
    assert film["festival_year"] == 2017 and film["film_year"] == 2016 and film["minutes"] == 102
    assert "English subtitles" in film["origin_language_label"] and detail["meta"]["latest_data"] == "2023-09-19"
    short, = invoke(0, INDEX.replace("kiki-love-to-love/", "short/example/#short-abcdef"), *SEARCH)["results"]
    assert short["key"] is None
    autumn = F["card"].replace(SHOW[1], "2014-autumn-events/archive/the-wind-rises-subtitled-version")
    mixed = F["header"].replace("1 result", "2 results") + F["card"] + autumn + "</html>"
    data = invoke(0, mixed, *SEARCH)
    festival, event = data["results"]
    assert data["meta"]["total"] == 2 and festival["programme"] == "NZIFF"
    assert event["key"] is None and event["programme"] == "Autumn Events" and event["festival_year"] == 2014
    invoke(2, DETAIL, "show", "2014-autumn-events/archive/the-wind-rises-subtitled-version")
    partial = invoke(0, mixed.replace("autumn-events", "unsupported"), *SEARCH)
    assert partial["results"] == [festival] and partial["meta"]["partial"]
    assert partial["meta"]["total"] == 2 and partial["meta"]["skipped"] == 1
    assert "card 2 Kiki, Love to Love" in partial["meta"]["warning"]
    duplicate = invoke(0, mixed.replace(autumn, F["card"]), *SEARCH)
    assert duplicate["meta"]["skipped"] == 1 and duplicate["results"] == [festival]
    no_slash = F["card"].replace("kiki-love-to-love/", "kiki-love-to-love")
    duplicate = invoke(0, mixed.replace(autumn, no_slash), *SEARCH)
    assert duplicate["meta"]["skipped"] == 1 and duplicate["results"] == [festival]
    invoke(6, INDEX.replace("archive-1/", "unsupported/"), *SEARCH)


def check_titles():
    literal = INDEX.replace(">Love</em>", ">Jean-Luc</em>").replace("Example", "Jean-Luc Godard")
    assert invoke(0, literal, "search", "Jean-Luc")["results"][0]["director_label"] == "Jean-Luc Godard"
    invoke(6, '<a rel=next>Next</a>' + literal, "search", "Jean-Luc")
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    dash = INDEX.replace(">Love</em>", ">Kiki Love to Love</em>")
    original = cli.SEARCH + "Kiki%E2%80%93Love%20to%20Love/"
    spaced = cli.SEARCH + "Kiki%20Love%20to%20Love/"
    first = (empty.replace("qxzvbnmzzq", "Kiki–Love to Love").encode(), "text/html", original)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[first, (dash.encode(), "text/html", spaced)]) as fetch:
        data = cli.lookup(["search", "Kiki–Love to Love"])
        assert [call.args[0] for call in fetch.call_args_list] == [original, spaced]
        assert data["meta"]["literal_url"] == original
    assert data["results"][0]["title_match"] and "Kiki%20Love" in data["meta"]["source_url"]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[first, cli.nzfetch.FetchError("down")]):
        assert cli.lookup(["search", "Kiki–Love to Love"])["error"]["code"] == 5
    invoke(6, INDEX, "search", "Kiki–Love to Love")
    other = INDEX.replace(">Love</em>", ">Marama’s Bay</em>")
    result = invoke(0, other, "search", "Marama’s Bay")
    assert not result["results"][0]["title_match"] and "No returned title" in result["meta"]["warning"]
    alt = other.replace("Kiki, el amor se hace", "Mārama’s Bay")
    assert invoke(0, alt, "search", "Marama’s Bay")["results"][0]["title_match"]
    credits = ('<section class="film-credits _clearfix"><div class="meta-block"><h4 class="title">With</h4>'
               '<div class="rich-content"><div><span itemprop="name">A (Lead)</span></div>, '
               '<div><span itemprop="name">B, C</span></div></div></div></section>')
    page = DETAIL.replace("</h1>", '</h1><h2 class="title-extra">Other &amp; More</h2>')
    detail = invoke(0, page.replace("</html>", credits + "</html>"), *SHOW)
    film, = detail["results"]
    with patch.object(cli, "lookup", return_value=detail), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(list(SHOW)) == 0
    assert "With | A (Lead), B, C" in out.getvalue() and "Other & More" in out.getvalue()
    assert film["credit_labels"] == {"With": "A (Lead), B, C"} and film["alternate_title"] == "Other & More"


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    check_titles()
    cards = "".join(F["card"].replace("kiki-love", f"{i}-love") for i in range(100))
    capped = invoke(0, F["header"].replace("1 result", "100 results") + cards + "</html>", *SEARCH)
    assert capped["meta"]["total"] is None and not capped["meta"]["paging_complete"]
    broken = cards.replace("archive-1/", "unsupported/", 1)
    mixed = invoke(0, F["header"].replace("1 result", "100 results") + broken + "</html>", *SEARCH)
    assert len(mixed["results"]) == 99 and mixed["meta"]["skipped"] == 1
    assert mixed["meta"]["total"] is None and not mixed["meta"]["paging_complete"]
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    query = ("search", "qxzvbnmzzq")
    data = invoke(0, empty, *query)
    invoke(0, empty, *query, final=cli.SEARCH + query[1])
    invoke(6, empty, *query, final=cli.SEARCH)
    invoke(6, empty, *SEARCH)
    invoke(0, empty.replace(query[1], "pagination"), "search", "pagination")
    invoke(6, empty.replace("repeat-search", "other"), *query)
    invoke(6, INDEX.replace(F["card"], "").replace("1 result", "0 results"), *SEARCH)
    assert data["results"] == [] and "No archive results" in data["meta"]["warning"]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (empty.encode(), "text/html", url)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(query) == 0 and "No archive results" in out.getvalue()
    for bad in ("<a rel='next'>Next</a>", "Unable to load", F["card"].replace("film-card", "changed"),
                '<div class="film-card"></div>', '<nav id="pagination"></nav>'):
        invoke(6, empty.replace("</html>", bad + "</html>"), *query)
    invoke(2, INDEX, "search", " ")
    invoke(2, DETAIL, "show", "2017/archive/../bad")
    invoke(6, "Unavailable<!--" + DETAIL.split("</html>")[0] + "--></html>", *SHOW)
    for bad in ("", INDEX[:-12], INDEX.replace("1 result", "2 results"), INDEX.replace("Love", "Other"),
                INDEX.replace("itemprop", "property"), '<a rel="next">' + INDEX):
        invoke(6, bad, *SEARCH)
    for bad in (DETAIL.replace("PT102M", "PT10M"), DETAIL.replace("dateModified", "edited"),
                DETAIL.replace("film-geo", "missing"), DETAIL.replace("2017/", "2027/")):
        invoke(6, bad, *SHOW)
    invoke(4, cli.nzfetch.Blocked("403"), *SHOW)
    missing = cli.nzfetch.FetchError("HTTP 404")
    missing.status = 404
    invoke(2, missing, "show", "2026/archive/qxzvbnmzzq")
    invoke(5, missing, *SEARCH)
    missing.retry_after = "30"
    assert invoke(5, missing, *SHOW)["error"]["retry_after"] == "30"
    invoke(5, cli.nzfetch.FetchError("unavailable"), *SEARCH)
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), *SEARCH)
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] archive cap, film year, runtime, changed pages and failures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
