#!/usr/bin/env python3
"""Deterministic listing checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import assert_empty_text, audit_skill
from smoke_test import PAGE, ITEM, check_fixture


def run(args, code, page=PAGE):
    output = StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    search = ["find", "test"]
    item = ["item", "used-test"]
    with patch.object(cli.nztime, "now", wraps=cli.nztime.now) as clock:
        run(item, 0, ITEM)
        clock.assert_called_once()
    assert run(search, 0)["meta"]["returned"] == 2
    assert run(["find", "sample2"], 0)["meta"]["returned"] == 1
    run(["find", "unknown"], 2)
    run(["item", "../used-test"], 2)
    run(search, 6, PAGE.replace("SAMPLE2", "SAMPLE1"))
    for field in ("SAMPLE1", "used-test/", "woocommerce-loop-product__title"):
        incomplete = PAGE.replace(field, "", 1)
        result = run(["find", "sample2"], 0, incomplete)
        assert [row["sku"] for row in result["results"]] == ["SAMPLE2"]
        info = result["meta"]
        assert info["partial"] and info["total"] == 2 and info["skipped_count"] == 1
        assert info["skipped_positions"] == [1]
        uncertain = run(["find", "sample1"], 6, incomplete)
        assert uncertain["meta"]["partial"] and uncertain["meta"]["skipped_positions"] == [1]
    run(search, 6, PAGE.replace("</html>", '<a rel="next"></a></html>'))
    for rel in ("rel=next", "rel='next'", 'REL = "alternate NEXT"'):
        run(search, 6, PAGE.replace("</html>", f'<link {rel} href="?page=2"></html>'))
    for link in ("<a class='next' href='?page=2'>2</a>", '<a href="?page=2"><span>Next</span></a>'):
        run(search, 6, PAGE.replace("</html>", link + "</html>"))
    blank = (f'<html><link rel="canonical" href="{cli.INDEX}"><main><ul><li class="no-product">'
             'No products were found matching your selection.</li></ul></main></html>')
    empty = run(search, 0, blank)
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    with patch.object(cli, "lookup", return_value=empty):
        assert_empty_text(cli.main, [], "No used cameras listed")
    main = blank[blank.index("<main>"):blank.index("</html>")]
    for bad in (f"<!--{main}-->", f"<template>{main}</template>", f"<div hidden>{main}</div>", f"<details>{main}</details>",
                main.replace("</main>", "<div class=item><a href='/product/used-canon/'>Canon</a> $500</div></main>"),
                main + "<p>There has been a critical error on this website.</p>"):
        run(search, 6, blank.replace(main, bad))
    run(search, 6, PAGE.replace("</html>", "<p>Showing 1\u201312 of 40 results</p></html>"))
    for old, new in (("<li ", "<li hidden "), ("No products were", "Products were"), ("</ul>", ""),
                     ("</li>", " Unable to load products.</li>"), ("</html>", "<a rel=next href='?page=2'>2</a></html>")):
        run(search, 6, blank.replace(old, new))
    for label in ("<del>In Stock</del>", "<span hidden>In Stock</span>"):
        run(item, 6, ITEM.replace(">In Stock<", f">{label}<"))
    assert run(item, 0, ITEM)["results"][0]["warranty"] == "30 Days"
    for label in ("Not in stock", "In Stock later", "Out of Stock"):
        run(item, 6, ITEM.replace(">In Stock<", f">{label}<"))
    run(item, 6, ITEM.replace("in-stock-label", "other"))
    sold = ITEM.replace("InStock", "OutOfStock").replace("in-stock-label", "out-of-stock-label")
    assert run(item, 0, sold.replace(">In Stock<", ">Out of Stock<"))["results"][0]["stock"] == "Out of Stock"
    for old, new in (("2099", "2010"), ("1,234", "1,235"), ("NZD", "AUD"), ("true", "false"),
                     ("InStock", "OutOfStock"), (">SAMPLE1", ">SAMPLE2"), ("</html>", ""),
                     ("used-test", "used-wrong"), ("<li>", "<p>")):
        run(item, 6, ITEM.replace(old, new))
    run(search, 6, "")
    missing = cli.nzfetch.FetchError("HTTP 404")
    missing.status = 404
    assert run(item, 2, missing)["error"]["type"] == "invalid_input"
    run(search, 5, missing)
    missing.retry_after = "30"
    assert run(item, 5, missing)["error"]["retry_after"] == "30"
    run(item, 4, cli.nzfetch.Blocked("HTTP 403"))
    run(search, 5, cli.nzfetch.FetchError("timeout"))
    run(search, 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(search, 4, limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["listing identity", "expired prices", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
