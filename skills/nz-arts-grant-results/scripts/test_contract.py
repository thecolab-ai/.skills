#!/usr/bin/env python3
"""Check round identity, date semantics, labelled figures and network errors offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import re
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SAMPLES = SKILL / "tests/fixtures"
PAGE = (SAMPLES / "round.html").read_text(encoding="utf-8")
INDEX = (SAMPLES / "rounds.xml").read_text(encoding="utf-8")
SLUG = "international-arts-impact-fund-2026"
LOOKUP = ["--round", SLUG]
FIND = ["--find", "creative impact 2026"]


def check(args, doc, code=0):
    stream = io.StringIO()
    with patch.object(cli, "fetch_reply", side_effect=[doc]), redirect_stdout(stream):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(stream.getvalue())
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    out = check(FIND, INDEX)
    slug = "early-career-fund---nga-toi-maori-2025---round-1"
    index = INDEX.replace(SLUG, slug)
    for words in ("Ngā Toi Māori", "Nga Toi Ma\u0304ori", "“Ngā Toi Māori” 2025—Round 1"):
        assert [r["round"] for r in check(["--find", words], index)["results"]] == [slug]
    for period in ("202223", "2022-23"):
        index = INDEX.replace(SLUG, "arts-and-culture-" + period)
        for words in ("Arts & Culture 2022–23", "culture 2022/23", "arts 202223"):
            assert check(["--find", words], index)["meta"]["returned"] == 1
    check(["--round", slug.replace("maori", "māori")], index, 2)
    assert out["meta"]["total"] == 3 and out["meta"]["returned"] == 2 and out["meta"]["paging_complete"]
    row, = check(["--find", "ARTS-International"], INDEX)["results"]
    assert row["round"] == SLUG and row["page_modified"] == "2026-12-22"
    url = cli.PREFIX + SLUG
    for final, code in ((url + "/", 0), (cli.PREFIX + "other", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", final)):
            assert cli.run(LOOKUP).get("error", {}).get("code", 0) == code
    result = check(LOOKUP, PAGE)
    record, = result["results"]
    assert result["meta"]["latest_data"] == record["results_posted"] == "2026-12-09"
    assert record["funding_awarded"] == "$2,414,500" and record["funding_requested"] == "$9,200,917"
    assert record["grants_awarded"] == 17 and record["eligible_applications"] == 55
    partial = re.sub(r'<div class="funding-results-stats">\s*<p [^>]+>55</p>.*?</div>', "", PAGE, flags=re.S)
    incomplete = check(LOOKUP, partial)
    assert incomplete["meta"]["partial"] and incomplete["results"][0]["eligible_applications"] is None


def programme():
    slug = "new-leaders-programme-2026"
    args = ["--round", slug]
    page = PAGE.split('<div class="funding-results-stats-container">')[0]
    page = page.replace(SLUG, slug).replace("International Arts Impact Fund", "New Leaders Programme")
    page += """<p class="m-content--p_intro">
    We received 40 eligible applications for the New Leaders Programme.<br/>
    We have selected 20 participants for the 2027 kāhui (cohort).</p></html>"""
    out = check(args, page)
    row, = out["results"]
    assert row["participants_selected"] == 20 and row["cohort_year"] == 2027
    assert row["eligible_applications"] == 40 and out["meta"]["partial"]
    assert row["funding_awarded"] is row["funding_requested"] is row["grants_awarded"] is None
    check(args, page.replace("participants", "grants"), 6)
    check(args, page.replace("<p class=", "<div hidden><p class=").replace("</p>", "</p></div>"), 6)
    check(args, page.replace("<p class=", "<!--<p class=").replace("</html>", "--></html>"), 6)
    check(args, page.replace("New Leaders Programme 2026", "Other"), 6)
    check(args, page.replace("</html>", '<div class="funding-results-stats"></div></html>'), 6)
    check(LOOKUP, page.replace(slug, SLUG), 6)
    stream = io.StringIO()
    with patch.object(cli, "fetch_reply", return_value=page), redirect_stdout(stream):
        assert cli.main(args) == 0
    assert "Participants selected 20 for cohort 2027" in stream.getvalue()


def partial_index():
    for old, new in (("2026-12-22", "2999-12-22"), ("2026-12-22", "bad"),
                     ("<lastmod>2026-12-22</lastmod>", "")):
        doc = INDEX.replace(old, new)
        meta = check(FIND, doc)["meta"]
        assert meta["returned"] == 2 and meta["total"] == 3 and meta["partial"]
        assert meta["skipped_count"] == 1 and meta["skipped"][0]["round"] == SLUG
        assert check(["--find", "international"], doc, 6)["meta"]["skipped"] == meta["skipped"]
    meta = check(FIND, INDEX.replace(SLUG, "odd_slug"))["meta"]
    assert meta["skipped"][0]["position"] == 2
    duplicate = INDEX.replace("round-1", "round-2")
    meta = check(["--find", "international"], duplicate)["meta"]
    assert meta["skipped_count"] == 2 and meta["returned"] == 1
    for stamp in ("2026-12-01", "2026-10-13"):
        damaged = duplicate.replace(stamp, "bad")
        meta = check(["--find", "international"], damaged)["meta"]
        assert meta["skipped_count"] == 2 and meta["total"] == 3
        check(FIND, damaged, 6)
    stream = io.StringIO()
    with patch.object(cli, "fetch_reply", return_value=doc), redirect_stdout(stream):
        assert cli.main(FIND) == 0
    assert SLUG in stream.getvalue() and "Skipped 1" in stream.getvalue()


def hostile():
    missing = (b'<html><link rel="canonical" href="https://creativenz.govt.nz/page-not-found" />'
               b'<h1 accesskey="[" aria-label="404 - Page not found">404 - Page not found</h1></html>')
    final = cli.BASE + "/Page-not-found?item=%2ffunding-and-support%2fresults%2ffunding-rounds%2fzzqxv94726"
    for body, target, code in ((missing, final, 2), (missing, final + "other", 6),
                               (PAGE.encode(), final, 6), (missing, cli.BASE + "/", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", target)):
            assert cli.run(["--round", "zzqxv94726"])["error"]["code"] == code
    for args in (["--round", ".."], ["--find", " "], ["--find", "nope"], [*FIND, *LOOKUP]):
        check(args, INDEX, 2)
    for doc in ("", INDEX[:-12], INDEX.replace("2026-", "2999-"),
                INDEX.replace("round-1", "round-2"), INDEX.replace("/funding-rounds/", "/other/"),
                INDEX.replace("<lastmod>", "<modified>")):
        check(FIND, doc, 6)
    hidden = PAGE.replace('<div class="funding-results-stats-container">', '<template>').replace("</html>", "</template></html>")
    check(LOOKUP, PAGE.replace('<div class="funding-results-stats-container">',
                               '<div class="funding-results-stats-container" style="display: none">'), 6)
    for doc in ("", hidden, PAGE[:-10], PAGE.replace(SLUG, "other"), PAGE.replace("Grants awarded", "Grants requested"),
                PAGE.replace("$2,414,500", "$2,414,50"), PAGE.replace("9 December 2026", "31 December 2999"),
                PAGE.replace("55</p>", "</p>"), PAGE.replace("Total funding requested", "Total funding awarded")):
        check(LOOKUP, doc, 6)
    check(LOOKUP, PAGE.replace("Results posted", "404 - Page not found"), 2)
    check(LOOKUP, cli.nzfetch.Blocked("403"), 4)
    check(FIND, cli.nzfetch.FetchError("timeout"), 5)
    limited = check(FIND, cli.nzfetch.RateLimited("429", retry_after="45"), 4)
    assert limited["error"]["retry_after"] == "45"


if __name__ == "__main__":
    fixtures()
    partial_index()
    programme()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
