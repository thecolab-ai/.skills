#!/usr/bin/env python3
"""Offline listing, sale and pagination checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, check_fixture
from contract_test import audit_skill


def run(args, code, page=PAGE):
    output = StringIO()
    with patch.object(cli, "fetch_reply", side_effect=[page]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def checks():
    check_fixture()
    args = ["specials", "--page", "2"]
    branded = PAGE.replace('<p class="card-title', '<p class="card-text card-brand" '
                           'data-test-info-type="brandName">A &amp; B</p><p class="card-title', 1)
    kit, cooler = run(["‘Spēciāls’", "--page", "2"], 0, branded)["results"]
    assert kit["brand"] == "A & B" and kit["non_sale_nzd"] == "113.00" and kit["displayed_nzd"] == "95.61"
    assert cooler["brand"] is None and cooler["non_sale_nzd"] is None
    old_brand = branded.replace('data-test-info-type="brandName"', 'old-data-test-info-type="brandName"')
    assert run(args, 0, old_brand)["results"][0]["brand"] is None
    assert run(args, 0, branded.replace("$113.00", "$1,012.30"))["results"][0]["non_sale_nzd"] == "1012.30"
    assert run(args, 0, branded.replace("$113.00", "TBC"))["results"][0]["non_sale_nzd"] is None
    renamed = branded.replace("data-product-non-sale-price-with-tax", "data-product-non-sale-price-with-tax-label")
    kit = run(args, 0, renamed)["results"][0]
    assert kit["displayed_nzd"] == "95.61" and kit["non_sale_nzd"] is None, kit
    with patch.object(cli, "fetch_reply", return_value=branded), redirect_stdout(StringIO()) as out:
        assert cli.main(args) == 0
    assert "Sample Kit (A & B)" in out.getvalue() and "NZD 95.61 (non-sale NZD 113.00)" in out.getvalue()
    broken = PAGE.replace('<li class="product"><article class="card ">\n<figure class="card-figure"><a',
                          '<li class="other"><article class="card ">\n<figure class="card-figure"><a')
    partial = run(args, 0, broken)
    assert partial["meta"]["skipped_names"] == {"page 2 card 2": "Sample Cooler"}
    assert partial["results"][0]["name"] == "Sample Kit"
    with patch.object(cli, "fetch_reply", return_value=broken), redirect_stdout(StringIO()) as out:
        assert cli.main(args) == 0
    assert "page 2 card 2 (Sample Cooler)" in out.getvalue()
    url = cli.page_url("specials", 1)
    for final, code in ((url + "/?page=2", 0), (url, 6), (url + "?page=3", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", final)):
            assert cli.lookup(args).get("error", {}).get("code", 0) == code
    assert "location" in run(args, 0)["meta"]["note"]
    # Stripping an embedded element must not join fragments into a verified amount.
    broken = PAGE.replace("$95.61", "$9<template>old</template>5.61")
    assert run(args, 0, broken)["meta"]["skipped"] == ["page 2 card 1"]
    assert run(args, 0, broken)["meta"]["skipped_names"] == {"page 2 card 1": "Sample Kit"}
    for bad in (["missing"], ["equipment", "--page", "0"], args + ["--unknown"]):
        run(bad, 2)
    spread = PAGE.replace(" price-now-section", "", 1).replace("$95.61", "$4.30 - $13.87")
    spread = spread.replace('<span data-product-price-with-tax',
                            '<span class="price-now-label" style="display: none;">Now:</span><span data-product-price-with-tax', 1)
    assert run(args, 0, spread)["results"][0]["displayed_nzd"] == "4.30 - 13.87"
    for upper in ("$3.00", "$4.3", "$0.00"):
        assert run(args, 0, spread.replace("$13.87", upper))["meta"]["skipped_count"] == 1
    run(["specials"], 6)
    for page in ("", PAGE[:-10], PAGE.replace("NZD", "AUD"), PAGE.replace("Specials", "Kegging"),
                 PAGE.replace(">2</a>", ">3</a>"), PAGE.replace("price-now-section", "previous-price"),
                 PAGE.replace("prev", "next"), PAGE.replace("kit.html", "cooler.html")):
        run(args, 6, page)
    more = '<link rel="next" href="https://www.brewshop.co.nz/brewshop-specials?page=3">'
    button = '<li class="pagination-item pagination-item--next"><a href="https://www.brewshop.co.nz/brewshop-specials?page=3">Next</a></li>'
    run(args, 6, more + PAGE)
    paged = run(args, 0, more + PAGE.replace("</main>", button + "</main>"))
    assert paged["meta"]["next_page"] == 3 and paged["meta"]["skipped_count"] == 10
    for old, new in (("$95.61", "$0.00"), ("$95.61", "$9.1"), ("Add to Cart", "Ask us"),
                     ("$95.61", "<del>$95.61</del>"), ('<article class', '<article hidden class'),
                     ("data-product-price-with-tax", "missing"), ("card-title", "name")):
        bad = PAGE.replace(old, new, 1)
        result = run(args, 0, bad)
        assert result["meta"]["partial"] and result["meta"]["skipped"] == ["page 2 card 1"]
        assert result["meta"]["returned"] == 1 and result["results"][0]["name"] == "Sample Cooler"
    out = StringIO()
    with patch.object(cli, "fetch_reply", return_value=bad), redirect_stdout(out):
        assert cli.main(args) == 0
    assert "Partial. Skipped 1 page 2 card 1" in out.getvalue()
    run(args, 4, cli.nzfetch.Blocked("403"))
    run(args, 5, cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
    assert run(args, 4, limited)["error"]["retry_after"] == "20"


def check_empty_listing():
    beyond = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty-page.html").read_text()
    run(["specials", "--page", "999"], 2, beyond)
    # Keep the observed category message and change only the canonical page for page one.
    empty = beyond.replace("?page=999", "")
    shell = empty.split("<p>")[0] + '<ul class="productGrid"></ul></main></body></html>'
    run(["specials"], 6, shell)
    args = ["specials"]
    for flags in (["--json"], []):
        with (patch.object(cli, "fetch_reply", return_value=empty),
              redirect_stdout(StringIO()) as out):
            assert cli.main(args + flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and "error" not in data
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
            assert "listed" in str(data["meta"]).lower()
        else:
            assert "listed" in out.getvalue().lower()
    for bad in (empty.replace("</main>", "unavailable</main>"),
                empty.replace("</html>", "<link rel='next'></html>"),
                empty.replace("</html>", "Under maintenance</html>"),
                empty.replace("</main>", "<article></article></main>")):
        run(args, 6, bad)


if __name__ == "__main__":
    check_empty_listing()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["current price", "order labels", "paging", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
