#!/usr/bin/env python3
"""Deterministic contract and offline search regression tests for nz-product-recalls."""
from __future__ import annotations

import io
import json
import sys
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
FIXTURES = SKILL_DIR / "tests" / "fixtures"
sys.path.insert(0, str(SKILL_DIR.parents[1] / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402

SEARCH_PAGE = (FIXTURES / "search-heater.html").read_text(encoding="utf-8")
DETAIL_PAGE = (FIXTURES / "product-recall-detail.html").read_text(encoding="utf-8")
CATEGORY_FORM = SEARCH_PAGE[: SEARCH_PAGE.index("</form>") + len("</form>")]


class FakeSite:
    """Behaves like the live listing: 12 notices a page, site-side search, stated total."""

    def __init__(self, total: int = 35, resolved_total: int | None = None, **quirks: object) -> None:
        self.total, self.resolved_total, self.quirks = total, resolved_total, quirks
        self.urls: list[str] = []

    def __call__(self, url: str, **_kwargs: object) -> str:
        self.urls.append(url)
        parsed = urllib.parse.urlparse(url)
        if parsed.path != "/recalls":
            if "missing" in parsed.path:
                raise cli.nzfetch.FetchError(f"HTTP 404 from {url}")
            if "detail" in self.quirks:
                return str(self.quirks["detail"])
            return DETAIL_PAGE.replace("/recalls/small-car-toy", parsed.path, 1)
        params = dict(urllib.parse.parse_qsl(parsed.query))
        term, start = params.get("q"), int(params.get("start", 0))
        total, slug = (self.total, "heater") if term or "category" in params else (1641, "newest-toy")
        if "resolved" in params and self.resolved_total is not None:
            total = self.resolved_total
        words = f' for <span class="recalls__result">"{self.quirks.get("echo", term)}"</span>' if term else ""
        category = self.quirks.get("category", "baby products" if params.get("category") == "4" else "all categories")
        noun = "result" if total == 1 else "results"
        sentence = f'<p class="recalls__resultsentence">Found {total}{" " + noun}{words} in <span>"{category}"</span></p>'
        if self.quirks.get("no_sentence"):
            sentence = ""
        rows = "" if self.quirks.get("no_rows") else "".join(
            f'<article class="recall"><a href="/recalls/{slug}-{n}"><time datetime="2026-09-04T00:00:00+12:00">x</time>'
            f'<h1 class="recall__title">{slug} {n}</h1></a></article>'
            for n in range(start, min(total, start + 12))
        )
        return CATEGORY_FORM + sentence + rows


def run(site: FakeSite, *argv: str) -> tuple[int, dict, str]:
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=site), \
            mock.patch.object(sys, "argv", ["cli.py", *argv]), redirect_stdout(out), redirect_stderr(err):
        code = cli.main()
    text = out.getvalue()
    return code, json.loads(text) if "--json" in argv and text else {"text": text}, err.getvalue()


def test_search_finds_notices_older_than_the_newest_page() -> None:
    """Regression: only the newest 12 of 1,641 notices were searched, with complete=true and no match."""
    code, result, err = run(FakeSite(), "search", "heater", "--json")
    assert code == 0, err
    assert result["data"], "a heater recall listed by the site was reported as not found"
    coverage = result["query"]["coverage"]
    assert coverage["site_total"] == 35 and coverage["listed"] == 35 and coverage["pages_fetched"] == 3, coverage
    assert len(result["data"]) == 20 and len(coverage["not_returned"]) == 15 and coverage["complete"] is False, coverage
    code, result, _ = run(FakeSite(), "search", "heater", "--limit", "35", "--json")
    assert len(result["data"]) == 35 and result["query"]["coverage"]["complete"] is True


def test_page_limit_is_reported_as_partial() -> None:
    _, result, _ = run(FakeSite(total=300), "search", "heater", "--max-pages", "2", "--limit", "1", "--json")
    coverage = result["query"]["coverage"]
    assert coverage["listed"] == 24 and coverage["site_total"] == 300 and coverage["complete"] is False
    assert any(text.startswith("PARTIAL") for text in result["warnings"])


def test_empty_result_never_reads_as_no_recall() -> None:
    code, result, _ = run(FakeSite(total=0, resolved_total=2), "search", "zzz", "--json")
    coverage = result["query"]["coverage"]
    assert code == 0 and result["data"] == [] and coverage["site_total"] == 0 and coverage["complete"] is False
    warnings = " ".join(result["warnings"])
    assert "not proof that no recall exists" in warnings and "2 resolved notice(s)" in warnings
    _, human, _ = run(FakeSite(total=0), "search", "zzz")
    assert "not proof that no recall exists" in human["text"] and human["text"].strip() != "[]"


def test_words_the_site_cannot_index() -> None:
    assert cli.site_terms("children's") == (["children"], [])
    assert cli.site_terms("e-scooter") == (["scooter"], ["e"])
    assert cli.site_terms("JOH-2000R") == (["JOH"], ["2000R"])
    code, _, err = run(FakeSite(), "search", "S2068", "--json")
    assert code == 7 and "says nothing about whether a recall exists" in err
    _, result, _ = run(FakeSite(), "search", "Goldair S2068", "--json")
    assert result["query"]["coverage"]["words_not_searched"] == ["S2068"]


def test_filters_are_validated_and_confirmed() -> None:
    for argv in (
        ["category", "zzz"], ["search", "heater", "--category", "products"], ["search", " "],
        ["search", "heater", "--from", "2026-02-01", "--to", "2026-01-01"], ["recall", ".."], ["recall", "missing"],
    ):
        code, _, err = run(FakeSite(), *argv, "--json")
        assert code == 2 and "invalid_input" in err, (argv, code, err)
    site = FakeSite()
    code, result, _ = run(site, "category", "baby", "--limit", "1", "--json")
    assert code == 0 and result["query"]["coverage"]["site_category"] == "Baby products"
    assert any("category=4" in url for url in site.urls)
    site = FakeSite()
    run(site, "search", "heater", "--from", "2026-09-01", "--limit", "1", "--json")
    assert any("from=1%2F9%2F2026" in url for url in site.urls), site.urls


def test_changed_or_ignored_filters_fail_closed() -> None:
    for site, argv in (
        (FakeSite(no_sentence=True), ["search", "heater"]), (FakeSite(no_rows=True), ["search", "heater"]),
        (FakeSite(echo="other"), ["search", "heater"]), (FakeSite(category="all categories"), ["category", "baby"]),
        (FakeSite(), ["search", "heater", "--from", "2026-10-01"]),
    ):
        code, _, err = run(site, *argv, "--json")
        assert code == 6 and "source_schema_failure" in err, (argv, code, err)


def test_supplier_checks_the_supplier_section() -> None:
    _, result, _ = run(FakeSite(total=3), "supplier", "Example Toys", "--json")
    assert len(result["data"]) == 3 and result["query"]["coverage"]["complete"] is True
    _, result, _ = run(FakeSite(total=3), "supplier", "sunburn", "--json")
    assert result["data"] == [] and len(result["query"]["coverage"]["not_returned"]) == 3
    assert result["query"]["coverage"]["complete"] is False


def test_holding_page_is_not_a_recall() -> None:
    """Regression: an HTTP 200 maintenance page with only an <h1> read as a published recall."""
    holding = "<html><body><h1>Scheduled maintenance</h1><p>We will be back soon.</p></body></html>"
    for argv in (["recall", "small-car-toy"], ["latest", "--limit", "1"], ["search", "heater", "--limit", "1"]):
        code, _, err = run(FakeSite(detail=holding), *argv, "--json")
        assert code == 6 and "source_schema_failure" in err, (argv, code, err)
    code, result, err = run(FakeSite(), "recall", "small-car-toy", "--json")
    assert code == 0 and result["data"][0]["hazard"] and result["data"][0]["remedy"], err


def test_generic_headings_do_not_make_a_recall() -> None:
    """Regression: "What to do" on a maintenance page was enough to publish a recall."""
    source = f"{cli.BASE}/small-car-toy"
    canonical = f'<link rel="canonical" href="{source}">'
    sections = (
        '<div class="recall__date">22 December 2026</div><h2>Hazard</h2><p>Recalls are unavailable.</p>'
        "<h2>What to do</h2><p>Try again later.</p><h2>Supplier Contact</h2><p>MBIE</p>"
    )
    template = ('<div class="recall__info recall__info--hazard"><h2>The Hazard!</h2><p>Fire.</p></div>'
                '<div class="recall__info recall__info--whattodo"><h2>What to do...</h2><p>Stop.</p></div>')
    recall_body = '<body data-pagetype="recallpage">'
    pages = {
        "generic headings": f"<h1>Scheduled maintenance</h1>{sections}",
        "same address": f"{canonical}<h1>Recalled products</h1>{sections}",
        "ordinary page type": f'{canonical}<body data-pagetype="page"><h1>Small car toy</h1>{sections}{template}',
        "recall type, generic headings": f"{canonical}{recall_body}<h1>Small car toy</h1>{sections}",
        "empty template": f"{canonical}{recall_body}<h1>Small car toy</h1>{sections}{template}".replace("<p>Fire.</p>", ""),
        "no date": f"{canonical}{recall_body}<h1>Small car toy</h1>{template}",
        "another notice": DETAIL_PAGE.replace("/recalls/small-car-toy", "/recalls/other-toy"),
        "the listing": SEARCH_PAGE,
    }
    for name, page in pages.items():
        code, result, err = run(FakeSite(detail=page), "recall", "small-car-toy", "--json")
        assert code == 6 and not result.get("data") and "source_schema_failure" in err, (name, code, result, err)


def test_real_notices_from_2014_and_2026_still_parse() -> None:
    for year, slug, hazard in (
        ("2014", "dulux-paint-metalshield-spraypak-etch-primer", "incorrect risk statements"),
        ("2026", "stoney-creek-kids-towel-hoodie-sold-at-various-retailers", "potential fire hazard"),
    ):
        page = (FIXTURES / f"notice-{year}.html").read_text(encoding="utf-8")
        code, result, err = run(FakeSite(detail=page), "recall", slug, "--json")
        assert code == 0, err
        record = result["data"][0]
        assert record["published"].endswith(year) and hazard in record["hazard"], record
        assert record["remedy"] and record["product_identifiers"], record


def test_real_listing_fixture() -> None:
    assert cli.parse_total(SEARCH_PAGE) == {"total": 35, "term": "heater", "category": "all categories"}
    assert cli.parse_total('<p class="recalls__resultsentence">Found 1 result for "x" in "all categories"</p>')["total"] == 1
    assert cli.parse_categories(SEARCH_PAGE)["Baby products"] == "4"
    assert len(cli.parse_list(SEARCH_PAGE, cli.BASE, "x")) == 2


def main() -> int:
    code = run_contract_test(SKILL_DIR)
    if code:
        return code
    tests = [value for name, value in globals().items() if name.startswith("test_") and callable(value)]
    for test in tests:
        test()
    print(f"[PASS] {len(tests)} offline Product Safety search regression tests", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
