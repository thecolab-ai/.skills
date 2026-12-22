#!/usr/bin/env python3
"""Deterministic repository contract and parser fixture tests for nz-comcom."""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
FIXTURES = SKILL_DIR / "tests" / "fixtures"
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402


def _listing_html() -> str:
    raw = (FIXTURES / "listing_cards.html").read_text(encoding="utf-8")
    # Exceed the old 2000-char fixed slice so status and info sit well past char 2000.
    return raw.replace("__LONG_PADDING__", "Detailed regulatory text. " * 110)


def test_parse_cards_boundaries_nested_divs_and_unescaped_urls() -> None:
    cards = cli.parse_cards(_listing_html(), 10)
    assert len(cards) == 3, f"expected 3 cards, got {len(cards)}: {cards}"

    # Card 1: must NOT bleed status/summary/meta from sibling sidebar.
    c1 = cards[0]
    assert c1["title"] == "Short Case Without Status", c1
    assert c1["url"] == "https://www.comcom.govt.nz/case-register/case-register-entries/short-case/", c1
    assert c1["status"] is None, f"bled status into card 1: {c1}"
    assert c1["summary"] is None, f"bled summary into card 1: {c1}"
    assert c1["meta"] is None, f"bled meta into card 1: {c1}"

    # Card 2: >2000 chars, nested divs, attributes with spaces, &amp;copy=2 unescaped once.
    c2 = cards[1]
    assert c2["title"] == "Long Nested Case", c2
    assert (
        c2["url"]
        == "https://www.comcom.govt.nz/case-register/case-register-entries/long-case/?tab=docs&copy=2&page=3"
    ), c2
    assert c2["status"] == "Open", f"truncated status past 2000 chars: {c2}"
    assert c2["summary"] and "electricity & gas regulation." in c2["summary"], c2
    assert len(c2["summary"]) > 2200, len(c2["summary"])
    assert c2["meta"] == "Electricity Outcome: Determination issued", c2

    # Card 3: single quotes, relative URL without leading slash, &amp; unescaped.
    c3 = cards[2]
    assert c3["title"] == "Sample & Relative News", c3
    assert (
        c3["url"]
        == "https://www.comcom.govt.nz/news-and-media/news-and-events/2026/sample-release/?ref=home&lang=en"
    ), c3
    assert c3["status"] == "Closed", c3
    assert c3["summary"] == "Brief summary for relative link test.", c3
    assert c3["meta"] == "Published 12 July 2026", c3


def test_parse_detail_fixture_pdfs_queries_fragments_and_unescape() -> None:
    detail_html = (FIXTURES / "detail_page.html").read_text(encoding="utf-8")
    page_url = "https://www.comcom.govt.nz/case-register/case-register-entries/asb-bank-ltd/"
    detail = cli.parse_detail(detail_html, page_url)

    assert detail["title"] == "ASB Bank Limited", detail
    assert detail["url"] == page_url, detail
    assert detail["summary"] == "Investigation into lender responsibility & consumer credit fees.", detail

    docs = detail["documents"]
    by_url = {d["url"]: d["name"] for d in docs}
    expected_urls = [
        "https://www.comcom.govt.nz/assets/pdf_file/0029/228476/Market-studies-guidelines.pdf",
        "https://www.comcom.govt.nz/files/decision-report.pdf?v=2",
        "https://www.comcom.govt.nz/files/appendix-tables.pdf#page=3",
        "https://www.comcom.govt.nz/dmsdocument/4567?download=1&v=2",
        "https://www.comcom.govt.nz/case-register/case-register-entries/asb-bank-ltd/attachments/summary.xlsx?rev=4&copy=1",
        "https://www.comcom.govt.nz/files/final-determination.pdf",
        "https://www.comcom.govt.nz/files/unnamed-annex.pdf?v=9",
    ]
    assert [d["url"] for d in docs] == expected_urls, docs
    assert by_url["https://www.comcom.govt.nz/dmsdocument/4567?download=1&v=2"] == "Determination & reasons", docs
    assert (
        by_url[
            "https://www.comcom.govt.nz/case-register/case-register-entries/asb-bank-ltd/attachments/summary.xlsx?rev=4&copy=1"
        ]
        == "Summary Workbook"
    ), docs
    assert by_url["https://www.comcom.govt.nz/files/unnamed-annex.pdf?v=9"] == "unnamed-annex.pdf", docs
    assert not any("should-not-extract" in u for u in by_url), docs
    assert not any("/search/" in u for u in by_url), docs


def test_page_json_respects_limit() -> None:
    detail_html = (FIXTURES / "detail_page.html").read_text(encoding="utf-8")
    buf = io.StringIO()
    with mock.patch.object(cli, "fetch", return_value=detail_html):
        with redirect_stdout(buf):
            rc = cli.main(["page", "/case-register/case-register-entries/asb-bank-ltd/", "--limit", "2", "--json"])
    assert rc == 0, rc
    payload = json.loads(buf.getvalue())
    assert len(payload["documents"]) == 2, payload["documents"]
    assert payload["documents"][1]["url"] == "https://www.comcom.govt.nz/files/decision-report.pdf?v=2", payload


def test_limit_zero_and_negative_rejected_with_exit_2() -> None:
    for argv in (
        ["search", "grocery", "--limit", "0", "--json"],
        ["search", "grocery", "--limit", "-1", "--json"],
        ["cases", "--limit", "0", "--json"],
        ["cases", "--keyword", "bank", "--limit", "-1", "--json"],
        ["news", "--limit", "0", "--json"],
        ["page", "/case-register/asb/", "--limit", "0", "--json"],
        ["page", "/case-register/asb/", "--limit", "-1", "--json"],
    ):
        err = io.StringIO()
        with mock.patch.object(cli, "fetch", side_effect=AssertionError("fetch must not run for invalid --limit")):
            with redirect_stderr(err):
                try:
                    cli.main(argv)
                    raise AssertionError(f"expected SystemExit(2) for {argv}")
                except SystemExit as exc:
                    assert exc.code == 2, f"{argv} exited with {exc.code}, stderr={err.getvalue()!r}"

    # Direct Python API also refuses <= 0 instead of returning 1 card.
    html = _listing_html()
    for bad in (0, -1):
        try:
            cli.parse_cards(html, bad)
            raise AssertionError(f"expected ValueError for parse_cards(html, {bad})")
        except ValueError:
            pass


def test_empty_search_vs_html_drift_fail_closed() -> None:
    # Legitimate zero-results search returns [] with exit 0.
    empty_html = (FIXTURES / "empty_search.html").read_text(encoding="utf-8")
    buf = io.StringIO()
    with mock.patch.object(cli, "fetch", return_value=empty_html):
        with redirect_stdout(buf):
            rc = cli.main(["search", "xyzzy-nonexistent", "--json"])
    assert rc == 0, rc
    payload = json.loads(buf.getvalue())
    assert payload["count"] == 0 and payload["results"] == [], payload

    # Drifted/redesigned HTML (even with "No results found" in <script> and "10 results" in text) fails closed with exit 6.
    drifted_html = (FIXTURES / "drifted_listing.html").read_text(encoding="utf-8")
    for argv in (
        ["search", "grocery", "--json"],
        ["cases", "--json"],
        ["news", "--json"],
    ):
        out = io.StringIO()
        err = io.StringIO()
        with mock.patch.object(cli, "fetch", return_value=drifted_html):
            with redirect_stdout(out), redirect_stderr(err):
                rc = cli.main(argv)
        assert rc == 6, f"{argv}: expected exit 6 on HTML drift, got {rc} (stdout={out.getvalue()!r}, stderr={err.getvalue()!r})"
        assert out.getvalue() == "", f"unexpected stdout on schema error: {out.getvalue()!r}"
        err_payload = json.loads(err.getvalue())
        assert err_payload["error"] == "schema_error", err_payload

    # card--has-link present but inner card__link drifted -> also exit 6.
    broken_card_html = '<html><body><article class="card card--has-link"><a class="renamed" href="/x">Broken</a></article></body></html>'
    err = io.StringIO()
    with mock.patch.object(cli, "fetch", return_value=broken_card_html):
        with redirect_stderr(err):
            rc = cli.main(["search", "grocery", "--json"])
    assert rc == 6, rc

    # Completely blank detail page fails closed with exit 6.
    err = io.StringIO()
    with mock.patch.object(cli, "fetch", return_value="<html><body></body></html>"):
        with redirect_stderr(err):
            rc = cli.main(["page", "/case-register/asb/", "--json"])
    assert rc == 6, rc


def test_fetch_passes_allowed_hosts_and_page_rejects_disallowed_host() -> None:
    captured: dict[str, object] = {}

    def fake_fetch_text(url: str, **kwargs: object) -> str:
        captured["url"] = url
        captured["kwargs"] = kwargs
        return "<html></html>"

    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=fake_fetch_text):
        cli.fetch("https://www.comcom.govt.nz/search/?q=test")

    kwargs = captured["kwargs"]
    assert isinstance(kwargs, dict)
    allowed = kwargs.get("allowed_hosts")
    assert allowed is not None and tuple(allowed) == ("www.comcom.govt.nz",), allowed

    # Disallowed host in `page` fails closed with exit 2 without touching fetch.
    err = io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text") as mocked_fetch:
        with redirect_stderr(err):
            rc = cli.main(["page", "https://evil.example/case-register/asb/", "--json"])
    assert rc == 2, rc
    assert not mocked_fetch.called


def _run_cases(keyword: str, listing: str, *extra: str) -> tuple[int, dict]:
    """Serve trimmed real pages: the listing for any search, the case page for any entry."""
    pages = {name: (FIXTURES / name).read_text(encoding="utf-8") for name in (listing, "case_tower.html")}

    def fake_fetch(url: str, timeout: int = 20) -> str:
        return pages["case_tower.html"] if "/case-register-entries/" in url else pages[listing]

    buf = io.StringIO()
    with mock.patch.object(cli, "fetch", side_effect=fake_fetch), redirect_stdout(buf):
        rc = cli.main(["cases", "-k", keyword, "--json", *extra])
    return rc, json.loads(buf.getvalue())


def test_cases_keyword_drops_unrelated_companies() -> None:
    # The site answers "Downer" with Tower Insurance, Ink Power and Trans Power.
    rc, payload = _run_cases("Downer", "cases_downer.html")
    assert rc == 0 and payload["results"] == [], f"unrelated companies returned as Downer cases: {payload['results']}"
    assert payload["site_total"] == 3 and payload["loose_hits_excluded"] == 3, payload
    assert any("looser hit" in note for note in payload["notes"]), payload["notes"]
    # Nothing matched, so the looser hits are shown for the reader to judge.
    assert payload["complete"] is False and len(payload["loose_hits"]) == 3, payload
    rc, payload = _run_cases("Downer", "cases_downer.html", "--include-loose")
    assert [hit["match"] for hit in payload["loose_hits"]] == ["fuzzy"] * 3, payload


def test_cases_keyword_keeps_real_matches() -> None:
    rc, payload = _run_cases("fonterra", "cases_fonterra.html")
    assert rc == 0 and payload["count"] == 5 and payload["complete"] is True, payload
    assert all(row["match"] == "card_text" for row in payload["results"]), payload
    assert "loose_hits" not in payload, payload
    rc, payload = _run_cases("fonterra", "cases_fonterra.html", "--limit", "2")
    assert payload["count"] == 2 and payload["matched"] == 5 and payload["complete"] is False, payload
    # A term that is only in the case page, or only in its document titles, still counts.
    for term in ("multi-policy discounts", "Settlement agreement"):
        rc, payload = _run_cases(term, "cases_downer.html")
        assert payload["results"] and payload["results"][0]["match"] == "case_page", (term, payload)


def test_cases_words_apart_are_not_a_name() -> None:
    page = (FIXTURES / "case_tower.html").read_text(encoding="utf-8").replace("</main>", "<p>Ask Citizens Advice about insurance. As a NZ insurer.</p></main>", 1)
    listing = (FIXTURES / "cases_downer.html").read_text(encoding="utf-8")
    with mock.patch.object(cli, "fetch", side_effect=lambda url, timeout=20: page if "/case-register-entries/" in url else listing):
        found = cli.find_cases("Citizens Insurance Limited", 20)
        assert found["results"] and {hit["match"] for hit in found["results"]} == {"words_apart"}, found
        assert any("someone else" in note for note in found["notes"]), found["notes"]
        assert cli.find_cases("ANZ", 20)["results"] == []


def test_cases_keyword_reports_unread_and_drift() -> None:
    listing = (FIXTURES / "cases_downer.html").read_text(encoding="utf-8")
    with mock.patch.object(cli, "fetch", side_effect=lambda url, timeout=20: (
        (FIXTURES / "case_tower.html").read_text(encoding="utf-8") if "/case-register-entries/" in url
        else listing.replace(':total="3"', ':total="400"')
    )):
        found = cli.find_cases("Downer", 20)
    assert found["complete"] is False and found["hits_not_checked"] > 0, found
    for broken in (listing.replace(":total=", ":count="), '<filter-page :total="9"></filter-page>'):
        with mock.patch.object(cli, "fetch", return_value=broken):
            try:
                cli.find_cases("Downer", 20)
                raise AssertionError("a changed page must not read as an empty register")
            except cli.SchemaError:
                pass


def test_cases_keyword_counts_distinct_urls_on_repeated_pages() -> None:
    listing = (FIXTURES / "cases_downer.html").read_text(encoding="utf-8")
    listing = (listing.replace(':total="3"', ':total="6"')
               .replace("Tower Insurance Limited", "Trade Me case one")
               .replace("Ink Power Limited", "Trade Me case two")
               .replace("Trans Power New Zealand Limited", "Trade Me case three"))
    buf = io.StringIO()
    with mock.patch.object(cli, "fetch", side_effect=[listing, listing]), redirect_stdout(buf):
        code = cli.main(["cases", "--keyword", "Trade Me", "--json"])
    payload = json.loads(buf.getvalue())
    assert code == 0 and payload["site_total"] == 6 and payload["count"] == 3, payload
    assert payload["complete"] is False and payload["hits_not_checked"] == 3, payload


def test_cases_keep_verified_cards_when_a_detail_has_no_timeline_or_fails() -> None:
    listing = (FIXTURES / "cases_downer.html").read_text(encoding="utf-8")
    fuzzy = next(card for card in cli.parse_cards(listing, 3) if card["title"].startswith("Ink Power"))
    empty = '<main><project-block project="" section="" page-type="case-register"></project-block></main>'
    broken = empty.replace('project=""', 'project="{"')

    def fake_fetch(url):
        if "/case-register-entries/" not in url:
            return listing
        if url == fuzzy["url"]:
            if isinstance(detail, Exception):
                raise detail
            return detail
        return empty

    for detail in (empty, broken, cli.ApiError("HTTP 503")):
        buf = io.StringIO()
        with mock.patch.object(cli, "fetch", side_effect=fake_fetch), redirect_stdout(buf):
            code = cli.main(["cases", "--keyword", "Tower Insurance", "--limit", "3", "--json"])
        assert code == 0, code
        payload = json.loads(buf.getvalue())
        assert [(hit["title"], hit["match"]) for hit in payload["results"]] == [("Tower Insurance Limited", "card_text")], payload
        assert payload["complete"] is (detail == empty), payload
        assert payload["hits_not_checked"] == int(detail != empty), payload
        if detail != empty:
            assert any(fuzzy["title"] in note and fuzzy["url"] in note for note in payload["notes"]), payload


def test_matches_keyword() -> None:
    for text, keyword in (("Trade Me Limited", "TradeMe"), ("Māui Gas", "maui"), ("Foo Ltd", "Foo Limited"), ("Vector's lines", "vector"), ("Trade Me", "Trade Me Ltd")):
        assert cli.matches_keyword(text, keyword), (text, keyword)
    for text, keyword in (("Tower Insurance", "Downer"), ("Ink Power", "Downer"), ("CentralPower", "power"), ("x", "---"), ("As a NZ bank", "ANZ")):
        assert not cli.matches_keyword(text, keyword), (text, keyword)


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_parse_cards_boundaries_nested_divs_and_unescaped_urls()
    test_parse_detail_fixture_pdfs_queries_fragments_and_unescape()
    test_page_json_respects_limit()
    test_limit_zero_and_negative_rejected_with_exit_2()
    test_empty_search_vs_html_drift_fail_closed()
    test_fetch_passes_allowed_hosts_and_page_rejects_disallowed_host()
    test_cases_keyword_drops_unrelated_companies()
    test_cases_keyword_keeps_real_matches()
    test_cases_words_apart_are_not_a_name()
    test_cases_keyword_reports_unread_and_drift()
    test_cases_keyword_counts_distinct_urls_on_repeated_pages()
    test_cases_keep_verified_cards_when_a_detail_has_no_timeline_or_fails()
    test_matches_keyword()
    print("[PASS] nz-comcom parser, limit, drift, detail-fixture, and allowed_hosts contract tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
