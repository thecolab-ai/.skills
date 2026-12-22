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
        "<html><body><nav>Site Nav</nav><main>"
        "<h1>Milk Recall</h1>"
        "<h2>Product information</h2><p>Batch ABC &lt;500g&gt;.</p>"
        "<h2>Who to contact</h2><p>Acme Foods.</p>"
        "</main><footer><p>Copyright MPI</p><script>var js='LEAK';</script></footer></body></html>"
    )
    d = mfr.parse_detail(detail_html, cli.BASE + "/milk", STAMP)
    assert d["contact"] == "Acme Foods.", repr(d["contact"])
    assert d["product_information"] == "Batch ABC <500g>.", repr(d["product_information"])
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


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_clean_strips_scripts_before_unescape()
    test_sections_and_parse_list_do_not_leak_footer_or_related()
    test_search_and_brand_do_not_match_json_keys_and_human_default()
    test_recall_rejects_dotdot_and_traversal()
    test_empty_and_blocked_never_read_as_no_recall()
    test_holding_page_is_not_a_recall()
    print("[PASS] nz-food-recalls parser, scoping, search, traversal, and human output contract tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
