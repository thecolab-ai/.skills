#!/usr/bin/env python3
"""Offline ASA listing and failure checks."""
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/listing.html").read_text(encoding="utf-8")


def query(body=PAGE, page=1, term="Example"):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[body]):
        return cli.run(["--keyword", term, "--page", str(page), "--json"])


def fixtures():
    result = query()
    meta = result["meta"]
    assert meta["paging_complete"] and meta["returned"] == meta["total"] == 2
    assert meta["source_url"].endswith("?_s=Example") and meta["retrieved_at"].endswith("Z")
    first, appeal = result["results"]
    assert first["title"] == "00/001 Example & Sample" and first["advertiser"] == "Example & Sample"
    assert first["date_label"] == "Date of meetings" and first["date"] == "6 October 2026 and 24 November 2026"
    assert first["outcome"] == "Upheld in part, Settled in part, Not Upheld in part."
    assert appeal["outcome"] is None and appeal["date"] is None and appeal["url"].endswith("00-002-appeal/")
    assert "Omitted" not in str(result)


def empties():
    """The real empty page has one notice in its results block and names the keyword only in a script."""
    notice = "<p>No results found.</p>"
    block = f'<div class="search-filter-query search-filter-query--id-3">\n{notice}\n</p></div>'
    script = "<script" + PAGE.split("<script")[1].split("</html>")[0].replace(
        '"maxPages":1', '"maxPages":0').replace('"foundPosts":2', '"foundPosts":0')
    page = "<html><body><main><h2>Search / Browse Decisions</h2>" + block + "</main>" + script + "</body></html>"
    refused = query(page)
    assert refused["error"]["code"] == 6 and "not for which keyword" in refused["error"]["message"]
    browse = page.replace('["Example"]', "[]")

    def look(body):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[body]):
            return cli.run(["--json"])

    data = look(browse)
    assert "error" not in data and data["results"] == [] and data["meta"]["total"] == 0
    for old, new in (
            (block, f"<!--{block}-->"), (block, f"<template>{block}</template>"), (block, f"<div hidden>{block}</div>"),
            (block, f"<details><summary>More</summary>{block}</details>"), (notice, ""),
            (notice, "<p hidden>No results found.</p>"), (notice, notice + "<p>The search is still loading</p>"),
            (notice, notice + "<p>Unable to load decisions</p>"), ("<main>", "<main><div hidden/>"),
            ("<body>", "<body><style>.search-filter-query p {display: none}</style>"),
            ("</main>", '<button data-href="?page=2">Next</button></main>'),
            ("</main>", "<a class='next page-numbers' href='/page/2/'>2</a></main>"),
            ("<body>", "<body><link href='/page/2/' rel=next>"), ("</main>", "<div><p>Unfinished</main>"),
            ('"values":[]', '"values":["Other"]'), ('"foundPosts":0', '"foundPosts":3')):
        assert old in browse
        result = look(browse.replace(old, new))
        assert result["error"]["code"] == 6 and not result["results"], new
    from contract_test import assert_empty_text
    with patch.object(cli, "run", return_value=data):
        assert_empty_text(cli.main, [], "No decisions listed")


def hostile():
    competitor = PAGE.replace("<strong>Complaint number: </strong>00/001",
                              "<strong>Competitor Complaint Number</strong>: 00/001 00/006").replace(
        "Complaint on behalf of:", "Complainant:").replace("Date of meetings", "Date of Decision")
    entry = query(competitor)["results"][0]
    assert entry["complaint_number"] == "00/001 00/006" and entry["appeal_number"] is None
    assert entry["advertiser"] == "Example & Sample" and "Omitted" not in str(entry)
    assert entry["date_label"] == "Date of Decision" and entry["date"].startswith("6 October")
    assert entry["outcome"].startswith("Upheld in part")
    assert entry["competitor_complaint_number"] == "00/001 00/006"
    split = PAGE.replace("Complaint on behalf of: </strong>Omitted", "Competitor complaint number: </strong>001")
    entry = query(split)["results"][0]
    assert entry["competitor_complaint_number"] == "001" and entry["complaint_number"] == "00/001"
    assert entry["advertiser"] == "Example & Sample"
    header = PAGE.replace("<strong>Complaint on behalf of: </strong>Omitted",
                          "<strong>Appeal Number</strong>: 00/004")
    response = query(header)["results"][0]
    assert response["advertiser"] == "Example & Sample" and response["outcome"].startswith("Upheld in part")
    assert response["appeal_number"] == "00/004" and response["complaint_number"] == "00/001"
    assert response["date"] == "6 October 2026 and 24 November 2026"
    alternate = header.replace("Date of meetings", "Date").replace(
        "<strong>Advertiser", "Applicant: Omitted<br /><strong>Advertiser")
    alt = query(alternate)["results"][0]
    assert alt["date_label"] == "Date" and alt["outcome"] == response["outcome"]
    assert "Omitted" not in str(alt)
    publisher = PAGE.replace("<strong>Advertiser</strong>", "<strong>Publisher</strong>").replace(
        "Advertisement:", "Publication:")
    record = query(publisher)["results"][0]
    assert record["advertiser"] is None and record["date"] == response["date"]
    assert record["outcome"] == response["outcome"]
    narrative = publisher.replace("<strong>Publication:", "<strong>Complaint:")
    assert query(narrative)["results"][0]["outcome"] is None
    page2 = PAGE.replace('"currentPage":1,"maxPages":1', '"currentPage":2,"maxPages":2').replace(
        '"foundPosts":2', '"foundPosts":22')
    meta = query(page2, 2)["meta"]
    assert not meta["paging_complete"] and meta["next_page"] is None and meta["total"] == 22
    assert meta["source_url"].endswith("/page/2/?_s=Example")
    for bad in ("", PAGE[:-10], page2, PAGE.replace("asa.co.nz", "other.invalid"),
                PAGE.replace("00-001-example", "00-002-appeal"), PAGE.replace("type-decision", "type-post", 1),
                PAGE.replace('"Example"', '"Other"'), PAGE.replace("Posts", "Items"),
                PAGE.replace('"foundPosts":2', '"foundPosts":3'), PAGE.replace("</article>", "", 1)):
        result = query(bad)
        assert not result["results"] and result["error"]["code"] == 6
    unknown = query(PAGE.replace("Outcome:", "New field:"))["results"][0]
    assert unknown["outcome"] is None
    empties()
    link = '<a href="/page/3/"><span>Next</span></a></html>'
    assert query(PAGE.replace("</html>", link))["error"]["code"] == 6
    assert query(PAGE.replace("</html>", "<p>No results found.</p></html>"))["error"]["code"] == 6
    assert query(page=0)["error"]["code"] == 2 and query(term=" ")["error"]["code"] == 2
    for exc, code in ((cli.nzfetch.Blocked("block"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="50"), 4)):
        result = query(exc)
        assert result["error"]["code"] == code
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert result["error"]["retry_after"] == "50"


if __name__ == "__main__":
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
