#!/usr/bin/env python3
"""Offline checks on trimmed pages from © NZ On Air."""
from testkit import ask, contract, fixture, outages

import cli

ONE = fixture("listing_1.html").replace("</strong> of <strong>10", "</strong> of <strong>2")
TWO = fixture("listing_2.html").replace("</strong> of <strong>10", "</strong> of <strong>2")
NEWS = "https://www.nzonair.govt.nz/news/"
PAGES = {cli.LISTING + "&p=1": ONE, cli.LISTING + "&p=2": TWO,
         NEWS + "where-are-the-audiences-2026/": fixture("general_2026.html"),
         NEWS + "where-are-the-audiences-2024/": fixture("general_2024.html")}


def listed() -> None:
    data = ask(PAGES, "editions")
    assert [(r["year"], r["group"]) for r in data["results"]] == [
        (2026, "general"), (2025, "children"), (2024, "general"), (2024, "other group")]
    assert data["results"][0]["published"] == "2026-08-11"  # the datetime attribute says 2018-05-05
    assert not any("Audience data" in r["title"] for r in data["results"])  # Nielsen ratings may not be reused


def found() -> None:
    newest = ask({k: v for k, v in PAGES.items() if "p=2" not in k}, "findings")  # page 1 is enough
    meta = newest["meta"]
    assert meta["edition"] == "Where Are The Audiences 2026" and meta["latest_data"] == "2026-08-11"
    texts = [r["text"] for r in newest["results"]]
    assert any(t.startswith("Linear TV (51%) has also edged out") for t in texts) and any("44% use each daily" in t for t in texts)
    assert "1701" in meta["survey_method"][0] and meta["documents"][0]["size"] == "PDF 3.6 MB"
    assert newest["results"][0]["section"] is None
    older = ask(PAGES, "findings", "2024", "--search", "spotify")
    row, = older["results"]
    assert row["text"] == "Spotify is tops for streaming reaching 35%" and row["under"].startswith("49% of New Zealanders stream")
    assert older["meta"]["group"] == "general" and "margin of error" in " ".join(older["meta"]["survey_method"])


def questions() -> None:
    none = ask(PAGES, "findings", "--search", "newspapers")
    assert none["results"] == [] and "not a zero" in none["meta"]["note"] and none["meta"]["documents"]
    ask(PAGES, "findings", "1999", code=2)
    assert "several" in ask(PAGES, "findings", "audiences", code=2)["error"]["message"]
    child = NEWS + "where-are-the-audiences-childrens-media-use-report-2025/"
    title = "Where Are The Audiences - Children's Media Use Report 2025"
    page = fixture("general_2026.html").replace("Where Are The Audiences 2026</span>", title + "</span>")
    data = ask({**PAGES, child: page}, "findings", "2025")
    assert data["meta"]["group"] == "children" and "not the survey of the whole population" in data["meta"]["warnings"][0]


def odd_pages() -> None:
    data = ask({**PAGES, cli.LISTING + "&p=2": TWO.replace("26 Aug 2024", "soon")}, "editions")
    assert data["meta"]["partial"] and len(data["results"]) == 3 and "2024" in data["meta"]["skipped"][0]
    for damaged in (ONE.replace("tile__link", "missing", 1), ONE.replace("/news/where-are-the-audiences-2026/", "")):
        data = ask({**PAGES, cli.LISTING + "&p=1": damaged}, "editions")
        assert data["meta"]["partial"] and all(r["url"] != cli.LISTING for r in data["results"])
    article = NEWS + "where-are-the-audiences-2026/"
    ask({**PAGES, article: fixture("general_2024.html")}, "findings", code=6)
    ask({**PAGES, article: fixture("general_2026.html").replace("rich-text", "other")}, "findings", code=6)
    ask({**PAGES, cli.LISTING + "&p=2": ONE}, "editions", code=6)


if __name__ == "__main__":
    contract()
    listed()
    found()
    questions()
    odd_pages()
    outages("editions")
    outages("findings")
    print("[PASS] editions, findings, search, groups, odd pages and outages")
