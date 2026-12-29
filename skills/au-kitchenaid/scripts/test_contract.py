#!/usr/bin/env python3
"""Offline store responses. The offers are in reverse order."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
URL = SAMPLE["page"]["url"]


def run(code, *args, data=SAMPLE, body=None, response=None):
    if body is None:
        body = '<script type="application/ld+json">' + json.dumps(data["page"]) + "</script></html>"
    if response is None:
        response = data["feed"]
    out = io.StringIO()
    replies = [response] if args[0] == "search" else [body, response]
    with patch.object(cli, "fetch", side_effect=replies), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    doc = json.loads(out.getvalue())
    assert actual == code, doc
    assert doc["meta"]["source_url"].startswith(cli.ROOT) and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["results"] == [] and doc["error"]["code"] == code
    return doc


def fixtures():
    reply = run(0, "product", URL)
    a, b = reply["results"]
    assert reply["meta"]["paging_complete"] and not reply["meta"]["partial"]
    assert a["sku"] == "TEST01" and a["price_aud"] == "25.00" and a["option"] == "Red"
    assert b["sku"] == "TEST02" and b["price_aud"] == "38.50" and b["availability"] == "OutOfStock"
    assert run(0, "product", "demo", "--find", "blue")["results"] == [b]
    assert run(0, "product", "demo", "--find", "test01")["results"] == [a]
    for change in ({"price": "28"}, {"priceCurrency": "NZD"}, {"availability": "https://schema.org/InStock"},
                   {"url": "https://example.invalid/"}, {"priceValidUntil": "2000-01-01"}, {"sku": ""}):
        bad = deepcopy(SAMPLE)
        bad["page"]["offers"][0].update(change)
        result = run(0, "product", URL, data=bad)
        assert result["results"] == [a]
        assert result["meta"]["partial"] and result["meta"]["skipped"][0]["position"] == 2
        run(6, "product", URL, "--find", "Blue", data=bad)
    bad = deepcopy(SAMPLE)
    bad["page"]["offers"].append(bad["page"]["offers"][0])
    assert run(0, "product", URL, data=bad)["meta"]["unmatched_offer_positions"] == [1, 3]
    bad["feed"]["variants"].pop()
    assert run(0, "product", URL, data=bad)["meta"]["partial"]
    bad["page"]["offers"] = []
    run(6, "product", URL, data=bad)
    search = dict(resources=dict(results=dict(products=SAMPLE["suggestions"])))
    found = run(0, "search", "demo", response=search)
    products = [dict(title="Sample", handle=f"item-{i}", url=f"/products/item-{i}")
                for i in range(cli.LIMIT + 1)]
    oversized = dict(resources=dict(results=dict(products=products)))
    run(6, "search", "demo", response=oversized)
    assert len(found["results"]) == 2 and found["meta"]["partial"] and not found["meta"]["paging_complete"]
    blank = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    for flags in (["--json"], []):
        args = ["search", "example"] + flags
        with patch.object(cli, "fetch", return_value=blank), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No suggestions listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    with patch.object(cli, "fetch", return_value=dict(blank, errors=["unavailable"])), redirect_stdout(io.StringIO()):
        assert cli.main(["search", "example", "--json"]) == 6
    run(2, "product", "../cart")
    run(2, "product", URL, "--find", "green")
    run(2, "search", " ")
    run(6, "search", "test", response={})
    run(6, "product", URL, body="<html>")
    run(6, "product", "another-handle")
    run(5, "product", URL, response=cli.nzfetch.FetchError("timeout"))
    run(4, "product", URL, body=cli.nzfetch.Blocked("403"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, "product", URL, body=limited)["error"]["retry_after"] == "60"


def check_product_links():
    a, b = run(0, "product", URL)["results"]
    selected = run(0, "product", b["url"])
    assert selected["results"] == [b] and selected["meta"]["verified"] == 2
    assert run(0, "product", b["url"], "--find", "“Tēst02”")["results"] == [b]
    run(2, "product", b["url"], "--find", a["sku"])
    run(2, "product", URL + "?variant=99")
    for suffix in ("?variant=0", "?variant=22&variant=11", "?variant=22#other", "?other=22"):
        run(2, "product", URL + suffix)
    bad = deepcopy(SAMPLE)
    bad["page"]["offers"][0]["price"] = "0"
    run(6, "product", b["url"], data=bad)
    assert run(0, "product", a["url"], data=bad)["meta"]["skipped"][0]["name"] == "Blue"
    bad["page"]["offers"][0]["url"] = URL + "?variant=33"
    meta = run(0, "product", URL, data=bad)["meta"]
    assert meta["unmatched_offers"] == [{"position": 1, "name": "TEST02"}]


def check_comparisons():
    sample = deepcopy(SAMPLE)
    red, blue = sample["feed"]["variants"]
    red["compare_at_price"] = 3499
    for invalid in (None, 0, 3850, 3700, "4000", True):
        blue["compare_at_price"] = invalid
        a, b = run(0, "product", URL, data=sample)["results"]
        assert a["compare_at_price_aud"] == "34.99" and a["price_aud"] == "25.00"
        assert b["compare_at_price_aud"] is None and b["price_aud"] == "38.50"
    with patch.object(cli, "fetch", side_effect=[
            '<script type="application/ld+json">' + json.dumps(sample["page"]) + "</script></html>",
            sample["feed"]]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["product", URL]) == 0
        assert out.getvalue().count("compare at AUD 34.99") == 1


def check_search_text():
    items = deepcopy(SAMPLE["suggestions"])
    items[1]["url"] = "/wrong"
    with patch.object(cli, "fetch", return_value={"resources": {"results": {"products": items}}}) as fetch:
        doc = cli.lookup(["search", "“Tīlt–Head”"])
        assert "q=tilt+head&" in fetch.call_args.args[0]
        assert doc["meta"]["skipped_count"] == 1 and doc["meta"]["skipped"][0]["name"] == "Test Mini"
        assert len(doc["results"]) == 1
        # The store returns a different top ten for "tilt head mixer".
        cli.lookup(["search", "tilt-head mixer"])
        assert "q=tilt-head+mixer&" in fetch.call_args.args[0]


def check_literal_search():
    blank = {"resources": {"results": {"products": []}}}
    with patch.object(cli, "fetch", return_value=blank) as fetch:
        assert "error" not in cli.lookup(["search", "tilt–head mixer", "--literal"])
        assert "q=tilt%E2%80%93head+mixer&" in fetch.call_args.args[0]
        assert cli.lookup(["product", URL, "--literal"])["error"]["code"] == 2
        assert fetch.call_count == 1


def check_sku_punctuation():
    sample = deepcopy(SAMPLE)
    sample["feed"]["variants"][0]["sku"] = sample["page"]["offers"][1]["sku"] = "TEST-01"
    for query in ("-", "test-01", "“Tēst–01”"):
        assert [r["sku"] for r in run(0, "product", URL, "--find", query, data=sample)["results"]] == ["TEST-01"]


def check_conflicting_price():
    body = json.dumps(SAMPLE["page"]).replace('"price": "25.0"', '"price": "95.0", "price": "25.0"')
    run(6, "product", URL, body='<script type="application/ld+json">' + body + "</script></html>")


def check_redirects():
    body = (ROOT / "tests/fixtures/empty.json").read_bytes()
    args = ["search", "blue sky"]
    path = "https://" + cli.HOST + "/search/suggest.json"
    params = f"resources[limit]={cli.LIMIT}&resources[type]=product"
    equivalent = path + "?" + params + "&q=blue%20sky"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", equivalent)):
        result = cli.lookup(args)
        assert "error" not in result and result["results"] == []
    conflicting = b'{"resources":{"results":{"products":[{}],"products":[]}}}'
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(conflicting, "", equivalent)):
        assert cli.lookup(args)["error"]["code"] == 6
    for final in (path, path + "?" + params, equivalent + "&q=other",
                  equivalent.replace("blue", "red"), equivalent.replace("/search/", "/other/")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", final)):
            assert cli.lookup(args)["error"]["code"] == 6
    for extra in ({"errors": ["offline"]}, {"next": 2}):
        payload = json.dumps(dict(json.loads(body), **extra)).encode()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(payload, "", equivalent)):
            assert cli.lookup(args)["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        raise SystemExit(1)
    fixtures()
    check_product_links()
    check_comparisons()
    check_search_text()
    check_literal_search()
    check_sku_punctuation()
    check_conflicting_price()
    print("[PASS] suggestions, variants, filters, conflicting offers and failures")
