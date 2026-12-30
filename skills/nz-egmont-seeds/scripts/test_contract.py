#!/usr/bin/env python3
"""Test seed listing identity, omissions and source errors offline."""
import io
from contextlib import redirect_stdout
from io import StringIO
import json
from unittest.mock import patch

import cli
from smoke_test import PAGE, PRODUCT, ROOT, fixtures
from contract_test import audit_skill


def run(page, code=0, args=("search", "pea")):
    out = StringIO()
    with patch.object(cli, "read_source", side_effect=[page]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code
    d = json.loads(out.getvalue())
    assert d["meta"]["retrieved_at"].endswith("Z") and d["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert d["error"]["code"] == code and not d["results"]
    return d


def card_checks():
    literal = PAGE.replace("quot;pea&", "quot;Māori-pea&")
    result = run(literal, args=["search", " Māori-pea ", "--literal"])
    assert "?q=M%C4%81ori-pea&" in result["meta"]["source_url"]
    assert run(PAGE.replace("_pos=2", "_pos=2bad"))["meta"]["skipped"] == ["result 2"]
    assert run(PAGE.replace("_pos=2", "_pos=2&amp;_pos=1"))["meta"]["skipped"] == ["result 2"]
    run("<h1>Scheduled maintenance</h1>" + PAGE, 6)
    run("<h1>Scheduled maintenance</h1>" + PRODUCT, 6, ["product", "test-pea"])
    packet = '<p class="text-sm fd-product-card__meta">SKU CF123 · 15 Seeds\n</p>'
    spec = ('<div class="fd-product-card__spec"><p class="text-xs fd-product-card__spec-label">'
            '<strong>Sow time</strong></p><p class="text-sm fd-product-card__spec-value">Spring</p></div>')
    page = PAGE.replace('</a>', '</a>' + packet + spec, 1)
    first, second = run(page)["results"]
    assert first["sku"] == "CF123" and first["packet_label"] == "15 Seeds"
    assert first["growing_labels"] == {"Sow time": "Spring"}
    corrupt = run(page.replace("15 Seeds", "&#xfffd; Seeds"))
    assert corrupt["results"][0]["packet_label"] is None and corrupt["meta"]["partial"]
    reversed_page = page.replace("Sow time", "Days to harvest").replace("Spring", "90 to 30 Days")
    assert run(reversed_page)["results"][0]["reversed_day_ranges"] == ["Days to harvest"]
    with patch.object(cli, "read_source", return_value=reversed_page), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["search", "pea"]) == 0
    assert "Reversed range as printed • Days to harvest" in out.getvalue()
    assert second["sku"] is second["packet_label"] is None and second["growing_labels"] == {}
    assert run(page.replace(" · 15 Seeds", ""))["results"][0]["sku"] == "CF123"
    missing = run(page.replace("Spring", ""))
    assert missing["results"][0]["growing_labels"] == {}
    assert missing["meta"]["skipped"] == ["result 1 growing label 1"]
    repeated = run(page.replace(spec, spec * 2))
    assert repeated["results"][0]["growing_labels"] == {"Sow time": None}
    assert repeated["meta"]["skipped_count"] == 1
    assert cli.keyword(" CF-123 ") == cli.keyword("“CF–123”") == "CF-123"
    assert cli.keyword("O’Brien") == cli.keyword("O'Brien") == "OBrien"
    with patch.object(cli, "read_source", return_value=page.replace('quot;pea&', 'quot;sweet pea&')) as get:
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["search", "“swēet–pea”"]) == 0
        get.assert_called_once_with(cli.SEARCH + "?q=sweet+pea&type=product&page=1")
        assert "SKU CF123" in out.getvalue() and "Packet 15 Seeds" in out.getvalue() and "Spring" in out.getvalue()
    for pos in ("999", "0"):
        data = run(page.replace("_pos=2", "_pos=" + pos))
        assert data["results"] == [first] and data["meta"]["skipped"] == ["result 2"]
    duplicate = page.replace("2 results", "3 results").replace("</html>", page[page.rindex('<div class="fd-product-card__info">'):])
    assert run(duplicate)["results"] == [first]
    detail = PRODUCT.replace('</h1>', '</h1><p class="fd-product-title-meta__botanical"> Pisum sativum </p>'
                             '<p class="text-sm text--uppercase fd-product-title-meta__sku"> SKU 00099 </p>')
    row = run(detail, args=["product", "test-pea"])["results"][0]
    assert row["sku"] == "00099" and row["botanical_name"] == "Pisum sativum"
    corrupt = run(detail.replace("Pisum", "Pis&#xfffd;m"), args=["product", "test-pea"])
    assert corrupt["results"][0]["botanical_name"] is None and corrupt["meta"]["partial"]
    with patch.object(cli, "read_source", return_value=detail), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["product", "test-pea"]) == 0
    assert "Botanical name Pisum sativum" in out.getvalue()


def checks():
    fixtures()
    card_checks()
    item = ["product", "test-pea"]
    assert run(PAGE)["meta"]["returned"] == 2
    assert run(PAGE.replace("_pos=1", "_bad=1"))["meta"]["skipped"] == ["result 1"]
    run(PAGE.replace("_pos=1", "_pos=2"), 6)
    run(PAGE.replace("test-pea", "other-pea"), 6)
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    search = ["search", "874623915637"]
    for flags in (["--json"], []):
        args = search + flags
        with patch.object(cli, "read_source", return_value=empty), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No products listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    run(empty.replace("<p ", "<!--<p ").replace("</p>", "</p>-->"), 6, search)
    for extra in ("Unable to load", "<a rel='next'></a>", '<div class="fd-product-card"></div>'):
        run(empty.replace("</main>", extra + "</main>"), 6, search)
    # A query echoed in the title is not a service error.
    run(empty.replace("874623915637", "service unavailable"), 0, ["search", "service unavailable"])
    outage = '<p role="alert">Search service unavailable</p>'
    run(empty.replace('<div class="grid-archive', outage + '<div class="grid-archive'), 6, search)
    run("<h1>Scheduled maintenance</h1>" + empty, 6, search)
    run(empty.replace("</main>", ""), 6, search)
    run(empty.replace("ProductGridContainer", "changed"), 6, search)
    run(PAGE.replace("2 results", "0 results"), 6)
    run(PAGE, 6, ["search", "other"])
    run(PAGE, 2, ["search", "pea", "--page", "0"])
    run(PAGE, 2, ["product", "../test"])
    for bad_handle in ("foo%2fbar", "foo%2e%2ebar", "foo%5cbar", "foo%252fbar", "foo%00bar", "foo%20bar", "foo%ZZ"):
        run(PAGE, 2, ["product", bad_handle])
    reg_page = PAGE.replace("test-pea", "test-pea%C2%AE")
    reg_search = run(reg_page, 0, ["search", "pea"])
    assert reg_search["meta"]["returned"] == 2 and not reg_search["meta"]["partial"]
    assert reg_search["results"][0]["handle"] == "test-pea%C2%AE"
    reg_prod = PRODUCT.replace("test-pea", "test-pea%c2%ae")
    reg_item = run(reg_prod, 0, ["product", "test-pea%C2%AE"])
    assert reg_item["results"][0]["url"].endswith("/products/test-pea%C2%AE")
    reg_item_lower = run(reg_prod, 0, ["product", "test-pea%c2%ae"])
    assert reg_item_lower["results"][0]["url"].endswith("/products/test-pea%C2%AE")
    page = PAGE.replace("2 results", "26 results").replace("Egmont Seeds", "Page 2– Egmont Seeds")
    page = page.replace("_pos=1", "_pos=25").replace("_pos=2\"", "_pos=26\"")
    page += '<span aria-current="page" aria-label="Page 2">2</span>'
    assert run(page, 0, ["search", "pea", "--page", "2"])["meta"]["next_page"] is None
    run(page, 6)
    run(PRODUCT.replace("test-pea", "wrong"), 6, item)
    run(PRODUCT.replace("</html>", ""), 6, item)
    for replacement in ("", "<del>6 to 24℃</del>", "<!--6 to 24℃-->"):
        d = run(PRODUCT.replace("6 to 24℃", replacement), 0, item)
        assert d["meta"]["partial"] and d["meta"]["skipped"] == ["Germination temperature"]
        assert d["results"][0]["growing_labels"] == {"Days to germination": "7 to 14 Days"}
    bad = run(PRODUCT.replace("7 to 14", "34 to 14"), 0, item)["results"][0]
    assert bad["reversed_day_ranges"] == ["Days to germination"]
    assert bad["growing_labels"]["Days to germination"] == "34 to 14 Days"
    run(cli.nzfetch.FetchError("timeout"), 5)
    run(cli.nzfetch.Blocked("403"), 4)
    assert run(cli.nzfetch.RateLimited("429", retry_after="60"), 4)["error"]["retry_after"] == "60"


def check_redirects():
    empty = (ROOT / "tests/fixtures/empty.html").read_bytes()
    query = "?type=product&page=1&q=874623915637"
    for final, code in ((cli.SEARCH + query, 0), (cli.SEARCH, 6), (cli.BASE + query, 6),
                        (cli.SEARCH + query.replace("page=1", "page=2"), 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty, "text/html", final)):
            assert cli.lookup(["search", "874623915637"]).get("error", {}).get("code", 0) == code


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
