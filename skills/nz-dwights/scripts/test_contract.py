#!/usr/bin/env python3
"""Offline tests for Dwights collection pagination, prices and source errors."""
import io
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch
import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, check_fixture


def run(code, page, *args):
    output = StringIO()
    with patch.object(cli, "read_source", side_effect=[page]), redirect_stdout(output):
        assert cli.main(["example", *args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def checks():
    check_fixture()
    # A link-only directory was accepted before support for broken list items.
    links = SAMPLE.replace("<li>", "").replace("</li>", "")
    assert run(0, links)["results"] == run(0, SAMPLE)["results"]
    badge = '<span class="grid-product__price--savings">Save $59.90</span>'
    for replacement in (badge.replace("<span ", "<span hidden "), "<del>" + badge + "</del>",
                        badge + badge.replace("59.90", "unknown")):
        row = run(0, SAMPLE.replace(badge, replacement))["results"][0]
        assert row["price_nzd"] == "539.10" and row["saving_nzd"] is None
    run(6, "<h1>Scheduled maintenance</h1>" + SAMPLE)
    assert cli.collection_handle("Men’s - Cāmping") == "mens-camping"
    bag, tent = run(0, SAMPLE)["results"]
    assert bag["saving_nzd"] == "59.90" and tent["saving_nzd"] is None
    assert run(0, SAMPLE.replace("59.90", "wrong"))["results"][0]["saving_nzd"] is None
    assert run(0, SAMPLE.replace("59.90", "12.34"))["results"][0]["saving_nzd"] == "12.34"
    broken = SAMPLE.replace('href="/products/missing"', 'href="/wrong"')
    meta = run(0, broken)["meta"]
    assert meta["returned"] == 2 and meta["skipped_count"] == 1 and "Missing" in meta["skipped"][0]
    with patch.object(cli, "read_source", return_value=SAMPLE.replace("collections/example", "collections/camping-chairs")) as get:
        with redirect_stdout(StringIO()) as out:
            assert cli.main(["“Cāmping–Chairs”"]) == 0
        get.assert_called_once_with(cli.BASE + "/collections/camping-chairs?country=NZ&page=1")
        assert "Listed saving NZD 59.90" in out.getvalue() and "Missing" in out.getvalue()
    assert run(0, SAMPLE)["meta"]["returned"] == 2
    clearance = SAMPLE.replace('<span class="grid-product__price--original">$1,599.99</span>', '')
    rows = run(0, clearance)["results"]
    assert rows[-1]["original_nzd"] is None and rows[-1]["offer_label"] == "CLEARANCE"
    output = StringIO()
    with patch.object(cli, "read_source", return_value=clearance), redirect_stdout(output):
        assert cli.main(["example"]) == 0
    assert "Partial, skipped 1" in output.getvalue() and "CLEARANCE" in output.getvalue()
    for bad in ("NZD", "</html>", "grid-product__member-current", "3 products", "canonical"):
        run(6, SAMPLE.replace(bad, "changed"))
    current = '<span class="grid-product__member-current">from $539.10 </span>'
    for bad in (SAMPLE.replace(current, "<del>" + current + "</del>"), SAMPLE.replace("539.10", "639.10")):
        assert run(0, bad)["meta"]["skipped_count"] == 2
    broken = run(0, SAMPLE.replace("539.10", "invalid"))
    assert broken["meta"]["skipped_count"] == 2 and len(broken["results"]) == 1
    for changed in ("", "1"):
        page = SAMPLE.replace('initial-position="3"', f'initial-position="{changed}"')
        meta = run(0, page)["meta"]
        assert meta["returned"] == 1 and meta["skipped_count"] == 2  # gap 2 plus damaged card 3
        assert sum("example-tent" in name for name in meta["skipped"]) == 1
        assert meta["returned"] + meta["skipped_count"] == meta["total"]
    trademark = SAMPLE.replace('/products/example-bag', '/products/example-bag%E2%84%A2')
    trademark = trademark.replace('handle="example-bag"', 'handle="example-bag™"')
    priced = run(0, trademark)
    assert len(priced["results"]) == 2
    assert priced["results"][0]["url"].endswith("/example-bag%E2%84%A2?country=NZ")
    for escape, literal in (("%2F", "/"), ("%5C", chr(92)), ("%252F", "%2F"), ("%FF", "�")):
        unsafe = trademark.replace("%E2%84%A2", escape).replace("™", literal)
        assert run(0, unsafe)["meta"]["returned"] == 1
    duplicate = run(0, SAMPLE.replace("example-tent", "example-bag"))
    assert duplicate["meta"]["partial"] and len(duplicate["results"]) == 1
    run(6, SAMPLE, "--page", "2")
    second = SAMPLE.replace('example">', 'example?page=2">').replace('3 products', '31 products')
    second = second.replace('</body>', '<span class="page current">2</span></body>')
    assert run(0, second, "--page", "2")["meta"]["next_page"] is None
    run(2, second.replace("31 products", "28 products"), "--page", "2")
    run(6, second.replace("</body>", "<a rel='next' href='?page=3'>Next</a></body>"), "--page", "2")
    run(6, SAMPLE.replace("3 products", "0 products"))
    run(2, SAMPLE, "--page", "0")
    assert cli.lookup(["../cart"])["error"]["code"] == 2
    run(2, cli.nzfetch.UnexpectedReply("HTTP 404"))
    run(4, cli.nzfetch.Blocked("challenge"))
    run(5, cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, limited)["error"]["retry_after"] == "60"


def check_empty():
    blank = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_text()
    args = ["beach-shelters"]
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli, "read_source", side_effect=[blank]), redirect_stdout(out):
            assert cli.main([*args, *flags]) == 0, out.getvalue()[:300]
        text = out.getvalue()
        assert "no products listed" in text.lower(), text[:300]
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["retrieved_at"] and data["meta"]["source_url"]
    stale = blank.replace('<div class="dw-collection-fallback__toolbar">', '<!--<div class="dw-collection-fallback__toolbar">')
    stale = stale.replace("</div>", "</div>-->", 1)
    with patch.object(cli, "read_source", return_value=stale):
        assert cli.lookup(args).get("error", {}).get("code") == 6
    for bad in ("<h1>Scheduled maintenance</h1>" + blank, blank.replace("</html>", "<a rel='next'>Next</a></html>"),
                blank.replace("Sorry, there are no products in this collection.", "Unavailable"),
                blank.replace("</html>", "<a rel='alternate next'>Next</a></html>"),
                blank.replace("</html>", "<a href='/products/example-tent'></a></html>"),
                blank.replace("0 products", "2 products"), blank.replace("</html>", SAMPLE)):
        with patch.object(cli, "read_source", return_value=bad):
            assert cli.lookup(args).get("error", {}).get("code") == 6


def check_redirects():
    base = cli.BASE + "/collections/example"
    for query, code in (("?page=1&country=NZ", 0), ("?page=1", 6), ("?country=NZ&page=2", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(SAMPLE.encode(), "text/html", base + query)):
            assert cli.lookup(["example"]).get("error", {}).get("code", 0) == code


if __name__ == "__main__":
    check_redirects()
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["grid offers", "missing cards", "paging", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
