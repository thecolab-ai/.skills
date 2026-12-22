#!/usr/bin/env python3
"""Deterministic repository contract and parser tests for nz-food-recalls."""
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
import mpi_food_recalls as mfr  # noqa: E402

STAMP = "2026-07-19T00:00:00Z"


def test_clean_strips_scripts_before_unescape() -> None:
    text = mfr.clean("<p>Keep &lt;3 years&gt; &amp; safe</p><script>var leak=1;</script><style>.x{color:red}</style>")
    assert text == "Keep <3 years> & safe", repr(text)


def test_sections_and_parse_list_do_not_leak_footer_or_related() -> None:
    detail_html = (
        f'<html><link rel="canonical" href="{cli.BASE}/milk"><body><nav>Site Nav</nav><main>'
        '<h1>Milk Recall</h1><div class="strapline-intro">Recalled on 1 July 2026 by Acme Foods.</div>'
        "<h2>Product information</h2><p>Batch ABC &lt;500g&gt;, use by 9 July.</p>"
        "<h2>Consumer advice</h2><p>Do not consume.</p>"
        "<h2>Who to contact</h2><p>Acme Foods.</p>"
        "</main><footer><p>Copyright MPI</p><script>var js='LEAK';</script></footer></body></html>"
    )
    d = mfr.parse_detail(detail_html, cli.BASE + "/milk", STAMP)
    assert d["contact"] == "Acme Foods.", repr(d["contact"])
    assert d["product_information"] == "Batch ABC <500g>, use by 9 July.", repr(d["product_information"])
    assert "Copyright" not in (d["contact"] or "") and "LEAK" not in (d["contact"] or "")

    list_html = (
        "<html><body><main>"
        '<h2>2026 recalls</h2><ul><li><a href = "/food-safety-home/food-recalls-and-complaints/recalled-food-products/r1">Recall 1 &amp; A</a></li></ul>'
        '<h2>Related information</h2><a href="/food-safety-home/food-recalls-and-complaints/recalled-food-products/related-link">Related</a>'
        '</main><footer><a href="/food-safety-home/food-recalls-and-complaints/recalled-food-products/footer-link">Footer</a></footer></body></html>'
    )
    rows = mfr.parse_list(list_html, cli.BASE, STAMP)
    assert [r["id"] for r in rows] == ["r1"], rows
    assert rows[0]["title"] == "Recall 1 & A", rows[0]


def test_search_and_brand_do_not_match_json_keys_and_human_default() -> None:
    list_html = (FIXTURES / "mpi-recalls.html").read_text(encoding="utf-8")
    detail_html = (FIXTURES / "mpi-recall-detail.html").read_text(encoding="utf-8")

    def fake_fetch(url: str, **kwargs):
        return list_html if url == cli.BASE else detail_html

    # JSON key names like 'source_url', 'retrieved_at', 'published' must NOT match.
    for cmd in (["search", "source_url", "--json"], ["brand", "retrieved_at", "--json"], ["search", "published", "--json"]):
        out = io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=fake_fetch), \
                mock.patch.object(sys, "argv", ["cli.py", *cmd]), redirect_stdout(out):
            rc = cli.main()
        assert rc == 0, rc
        assert json.loads(out.getvalue())["data"] == [], (cmd, out.getvalue())

    # Real content match works for brand & search.
    out = io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=fake_fetch), \
            mock.patch.object(sys, "argv", ["cli.py", "brand", "Example brand", "--json"]), redirect_stdout(out):
        rc = cli.main()
    assert rc == 0 and len(json.loads(out.getvalue())["data"]) == 1

    # Default (no --json) outputs human text, not raw JSON.
    out_human = io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=fake_fetch), \
            mock.patch.object(sys, "argv", ["cli.py", "latest", "--limit", "1"]), redirect_stdout(out_human):
        rc = cli.main()
    assert rc == 0
    human_text = out_human.getvalue()
    assert not human_text.lstrip().startswith("["), human_text
    assert "MPI food recalls: 1 notice(s)" in human_text, human_text


def test_recall_rejects_dotdot_and_traversal() -> None:
    for bad in ("..", ".", "../other", "foo..bar", "abc?x=1", "abc#frag"):
        err = io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=AssertionError("must not fetch")), \
                mock.patch.object(sys, "argv", ["cli.py", "recall", bad, "--json"]), redirect_stderr(err):
            rc = cli.main()
        assert rc == 2, (bad, rc, err.getvalue())


def test_empty_and_blocked_never_read_as_no_recall() -> None:
    list_html = (FIXTURES / "mpi-recalls.html").read_text(encoding="utf-8")
    detail_html = (FIXTURES / "mpi-recall-detail.html").read_text(encoding="utf-8")
    pages = lambda url, **kwargs: list_html if url == cli.BASE else detail_html  # noqa: E731
    for argv in (["search", "zzqq", "--json"], ["search", "zzqq"]):
        out = io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=pages), \
                mock.patch.object(sys, "argv", ["cli.py", *argv]), redirect_stdout(out):
            assert cli.main() == 0
        assert "not proof that no recall exists" in out.getvalue() and cli.BASE in out.getvalue(), out.getvalue()
        if "--json" in argv:
            assert json.loads(out.getvalue())["query"]["coverage"]["complete"] is False
    for error in (cli.nzfetch.Blocked("challenge"), cli.nzfetch.RateLimited("slow", retry_after="60")):
        err = io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=error), \
                mock.patch.object(sys, "argv", ["cli.py", "search", "milk", "--json"]), redirect_stderr(err):
            assert cli.main() == 4
        assert "says nothing about whether a recall exists" in err.getvalue() and cli.BASE in err.getvalue()


def test_text_answers_say_what_was_not_checked_or_shown() -> None:
    """Regression: only the JSON answer said that older notices were not read or that matches were cut."""
    detail_html = (FIXTURES / "mpi-recall-detail.html").read_text(encoding="utf-8")
    rows = [{"id": f"r{n}", "title": f"Notice {n}", "source_url": f"{cli.BASE}/r{n}"} for n in range(130)]
    listed = lambda count: (mock.patch.object(cli, "parse_list", return_value=rows[:count]),  # noqa: E731
                            mock.patch.object(cli, "_detail", side_effect=lambda row, stamp: {**mfr.parse_detail(detail_html, cli.BASE + "/example-brand-product", stamp), **row}),
                            mock.patch.object(cli.nzfetch, "fetch_text", return_value=""))

    def answer(count, *argv):
        out = io.StringIO()
        one, two, three = listed(count)
        with one, two, three, mock.patch.object(sys, "argv", ["cli.py", *argv]), redirect_stdout(out):
            assert cli.main() == 0
        return out.getvalue()

    text = answer(130, "search", "zzqq")
    assert "PARTIAL: only the newest" in text and "of 130 listed" in text, text
    text = answer(3, "search", "notice", "--limit", "2")
    assert "PARTIAL: 3 notices matched and 2 are shown" in text, text
    coverage = json.loads(answer(3, "search", "notice", "--limit", "2", "--json"))["query"]["coverage"]
    assert (coverage["matched"], coverage["returned"], coverage["complete"]) == (3, 2, False), coverage
    assert "PARTIAL" not in answer(3, "search", "notice", "--limit", "5")


def test_an_empty_search_is_refused_before_any_request() -> None:
    for argv in (["search", ""], ["brand", " "]):
        with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=AssertionError("must not fetch")), \
                mock.patch.object(sys, "argv", ["cli.py", *argv]), redirect_stderr(io.StringIO()):
            assert cli.main() == 2, argv


def test_a_503_keeps_its_retry_time() -> None:
    failure, err = cli.nzfetch.FetchError("HTTP 503"), io.StringIO()
    failure.retry_after = "75"
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=failure), \
            mock.patch.object(sys, "argv", ["cli.py", "latest"]), redirect_stderr(err):
        assert cli.main() == 5
    assert json.loads(err.getvalue())["retry_after"] == "75", err.getvalue()


def test_holding_page_is_not_a_recall() -> None:
    """Regression: an HTTP 200 maintenance page with only an <h1> read as a published recall."""
    holding = "<html><body><main><h1>Scheduled maintenance</h1><p>We will be back soon.</p></main></body></html>"
    try:
        mfr.parse_detail(holding, cli.BASE + "/x", STAMP)
    except ValueError:
        pass
    else:
        raise AssertionError("a maintenance page was accepted as a recall notice")
    err = io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", return_value=holding), \
            mock.patch.object(sys, "argv", ["cli.py", "recall", "x", "--json"]), redirect_stderr(err):
        assert cli.main() == 6, err.getvalue()
    assert "source_schema_failure" in err.getvalue()


def recall(ident: str, page: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", return_value=page), \
            mock.patch.object(sys, "argv", ["cli.py", "recall", ident, "--json"]), redirect_stdout(out), redirect_stderr(err):
        code = cli.main()
    return code, out.getvalue(), err.getvalue()


def test_generic_headings_do_not_make_a_recall() -> None:
    """Regression: "Who to contact" on a maintenance page was enough to publish a recall."""
    canonical = f'<link rel="canonical" href="{cli.BASE}/example-brand-product">'
    sections = (
        "<h2>Product information</h2><p>Batch details are unavailable.</p><h2>Consumer advice</h2><p>Try later.</p>"
        "<h2>What to do if you bought the product</h2><p>Try later.</p><h2>Who to contact</h2><p>MPI.</p>"
    )
    intro = '<div class="strapline-intro">{}</div>'
    dated = intro.format("22 December 2026: food recalls are being updated.")
    detail = (FIXTURES / "mpi-recall-detail.html").read_text(encoding="utf-8")
    dated_page = (
        f"{canonical}<h1>Food recall service maintenance</h1>"
        + intro.format("<p>22 December 2026: Recall search is undergoing maintenance.</p>")
        + "<h2>Product information</h2><p>Batch details for 2026 are temporarily unavailable.</p>"
        "<h2>Consumer advice</h2><p>Please check back after service resumes.</p>"
    )
    pages = {
        "dated maintenance page": dated_page,
        "generic headings": f"<h1>Scheduled maintenance</h1>{sections}",
        "same address": f"{canonical}<h1>Food recalls</h1>{sections}",
        "undated intro": f"{canonical}<h1>Food recalls</h1>{intro.format('Food recalls are unavailable.')}{sections}",
        "no product": f"{canonical}<h1>Food recalls</h1>{dated}{sections}",
        "another notice": detail.replace("/example-brand-product", "/other-product"),
        "the list page": detail.replace("/example-brand-product", ""),
        "no canonical address": detail[detail.index("<h1>"):],
    }
    for name, page in pages.items():
        code, out, err = recall("example-brand-product", page)
        assert code == 6 and not out and "source_schema_failure" in err, (name, code, out, err)


def test_every_wording_of_a_real_notice_parses() -> None:
    """Intro and product wording seen on live notices from 2016 to 2026."""
    table = "<table><tr><th>Product type</th><td>Seeds</td></tr><tr><th>Name of product (size)</th><td>X</td></tr></table>"
    affected = "<h2>Product information</h2><p>X with Best Before 26.04.2027 was affected by this recall.</p>"
    for intro in (
        "7 June 2016: X Ltd is recalling a specific batch of its X brand raisins.",
        "7 June 2016 : Importers are recalling all batches of X.",
        "Recalled on 9 June 2026 by X Limited.",
        "Updated on 28 October 2020: This recall has been extended to include an additional product.",
        "Update on 10 June 2025: This recall has been updated to include X.",
        "X Seafoods is recalling a specific batch of its oysters because of E. coli.",
        "24 July 2020: Specific cheese products from the X and Y brands are being recalled due to Listeria.",
        "13 June 2025: X recalling all batches and all dates of its X brand garlic.",
        "Update 12 March 2019: X Ltd is expanding this recall to include all batches of additional products.",
        "4 April 2024: MPI has issued a Chief Executive Privileged Statement under Section 289 of the Food Act 2014, warning consumers about X.",
    ):
        for product in (table, affected):
            page = (
                f'<link rel="canonical" href="{cli.BASE}/x-brand"><h1>X brand</h1><div class="strapline-intro">{intro}</div>'
                f"{product}<h2>Consumer advice</h2><p>Do not eat it.</p>"
            )
            code, out, err = recall("x-brand", page)
            assert code == 0 and json.loads(out)["data"][0]["consumer_action"] == "Do not eat it.", (intro, err)


def test_real_notices_from_2016_and_2026_still_parse() -> None:
    for year, slug, text in (
        ("2016", "eta-brand-chocolate-raisins", "Eta brand Chocolate Raisins"),
        ("2026", "pams-brand-simmer-sauces-recalled-as-the-products-may-cause-injury-due-to-a-packaging-fault-damaged-glass-jar",
         "damaged glass jar"),
    ):
        code, out, err = recall(slug, (FIXTURES / f"mpi-notice-{year}.html").read_text(encoding="utf-8"))
        assert code == 0, err
        record = json.loads(out)["data"][0]
        assert text in record["title"] and "0800" in record["contact"], record


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_clean_strips_scripts_before_unescape()
    test_sections_and_parse_list_do_not_leak_footer_or_related()
    test_search_and_brand_do_not_match_json_keys_and_human_default()
    test_recall_rejects_dotdot_and_traversal()
    test_empty_and_blocked_never_read_as_no_recall()
    test_text_answers_say_what_was_not_checked_or_shown()
    test_a_503_keeps_its_retry_time()
    test_an_empty_search_is_refused_before_any_request()
    test_holding_page_is_not_a_recall()
    test_every_wording_of_a_real_notice_parses()
    test_generic_headings_do_not_make_a_recall()
    test_real_notices_from_2016_and_2026_still_parse()
    print("[PASS] nz-food-recalls parser, scoping, search, traversal, and human output contract tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
