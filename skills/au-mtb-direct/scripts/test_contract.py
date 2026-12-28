#!/usr/bin/env python3
"""Offline MTB Direct tests."""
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


def page(data):
    grid = "".join("{productid: " + s + "}" for s in data["grid"])
    return (f'<link rel="canonical" href="{URL}">' + grid + '<script type="application/ld+json">'
            + json.dumps(data["page"]) + "</script></html>")


def run(code, response, mode="product", value=URL):
    out = io.StringIO()
    with patch.object(cli, "fetch", side_effect=[response]), redirect_stdout(out):
        actual = cli.main([mode, value, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data
    assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def fixtures():
    reply = run(0, page(SAMPLE))
    a, b = reply["results"]
    assert reply["meta"]["paging_complete"] and not reply["meta"]["partial"]
    assert a["sku"] == "10052875" and a["price_aud"] == "19.95" and "Semi-Metallic" in a["name"]
    assert b["sku"] == "10052876" and b["price_aud"] == "29.95" and "Sintered" in b["name"]
    labelled = deepcopy(SAMPLE)
    options = '[{"label":"Pad Compound","value":"Sintered"}]'
    labelled["grid"][1] = labelled["grid"][1].replace("available:", "pdpgriddata: " + options + ",\n available:")
    detail = run(0, page(labelled))
    assert detail["results"][1]["options"] == {"Pad Compound": "Sintered"}
    single = deepcopy(SAMPLE)
    single["grid"] = []
    single["page"]["offers"] = [dict(single["page"]["offers"][0], url=URL + "?variant=12")]
    label = '<div class="product-option"><dt>Colour: </dt><dd>Black &amp; White</dd></div>'
    path = cli.urlsplit(URL).path
    variant = f'<a href="{path}" class="product__title">Example</a><dl>{label}</dl>' + page(single)
    assert run(0, variant)["results"][0]["options"] == {"Colour": "Black & White"}
    assert not run(0, variant.replace(path, path + "-other", 1))["results"][0]["options"]
    for bad in (label + label, label.replace("dd", "p")):
        data = run(0, variant.replace(label, bad))
        assert data["meta"]["partial"] and data["results"][0]["issues"] and not data["results"][0]["options"]
    for bad_options in ("null", "[{}]", options[:-1] + "," + options[1:]):
        data = run(0, page(labelled).replace(options, bad_options))
        assert data["meta"]["partial"] and len(data["results"]) == 2
        assert data["results"][1]["issues"] and not data["results"][1]["options"]
    for change in ({"price": 28}, {"priceCurrency": "NZD"}, {"availability": "http://schema.org/OutOfStock"},
                   {"url": "https://example.invalid/"}, {"price": None}, {"sku": ""}):
        bad = deepcopy(SAMPLE)
        bad["page"]["offers"][1].update(change)
        result = run(0, page(bad))
        assert result["results"] == [a]
        assert result["meta"]["partial"] and result["meta"]["skipped"][0]["position"] == 2
        if change.get("sku") != "":
            assert result["meta"]["skipped"][0]["name"] == "10052876"
    sparse = deepcopy(SAMPLE)
    sparse["grid"].pop()
    sparse["page"]["offers"][1]["availability"] = "http://schema.org/OutOfStock"
    reply = run(0, page(sparse))
    assert reply["meta"]["partial"] and reply["results"][1]["issues"]
    assert reply["results"][1]["availability"] == "OutOfStock"
    sparse["page"]["offers"].append(sparse["page"]["offers"][1])
    assert run(0, page(sparse))["meta"]["skipped_count"] == 2
    search = dict(resources=dict(results=dict(products=SAMPLE["suggestions"])))
    found = run(0, search, "search", "deore")
    enriched = deepcopy(search)
    first, second = enriched["resources"]["results"]["products"]
    first.update(price_min="80.00", price_max="89.95", available=True, vendor="Shimano")
    second.update(price_min="29.95", price_max="29.95", available=False, vendor="DERT")
    with patch.object(cli, "fetch", return_value=enriched) as fetch:
        rows = cli.lookup(["search", "Dēore RD–M6000 Women’s"])["results"]
        assert "q=deore+rd-m6000+women%27s&" in fetch.call_args.args[0]
        for term in ('29" tyre', '29″ tyre', '29” tyre'):
            cli.lookup(["search", term])
            assert "q=29%22+tyre&" in fetch.call_args.args[0]
        cli.lookup(["search", "Dēore", "--literal"])
        assert "q=D%C4%93ore&" in fetch.call_args.args[0]
        assert rows[0]["price_min_aud"] == "80.00" and rows[0]["price_max_aud"] == "89.95"
        assert rows[0]["available"] is True and rows[0]["vendor"] == "Shimano"
        assert rows[1]["available"] is False
        out = io.StringIO()
        with redirect_stdout(out):
            assert cli.main(["search", "deore"]) == 0
        assert "80.00" in out.getvalue() and "89.95" in out.getvalue() and "unavailable" in out.getvalue()
        with patch.object(cli, "fetch", return_value=page(labelled)), redirect_stdout(out):
            assert cli.main(["product", URL]) == 0
        assert "Pad Compound" in out.getvalue()
    for lo, hi in (("bad", "19.95"), ("29.95", "19.95"), ("0.00", "0.00")):
        first.update(price_min=lo, price_max=hi, available="false")
        row = run(0, enriched, "search", "deore")["results"][0]
        assert row["price_min_aud"] is None and row["price_max_aud"] is None and row["available"] is None
    second["url"] = "/products/wrong"
    result = run(0, enriched, "search", "deore")
    assert result["meta"]["skipped"][0]["name"] == second["title"]
    first["url"] = None
    run(6, enriched, "search", "deore")
    duplicate = deepcopy(SAMPLE)
    duplicate["page"]["offers"].append(duplicate["page"]["offers"][0])
    assert [s["name"] for s in run(0, page(duplicate))["meta"]["skipped"]] == ["10052875"] * 2
    products = [dict(title="Sample", handle=f"item-{i}", url=f"/products/item-{i}")
                for i in range(cli.LIMIT + 1)]
    oversized = dict(resources=dict(results=dict(products=products)))
    run(6, oversized, "search", "deore")
    assert len(found["results"]) == 2 and found["meta"]["partial"] and not found["meta"]["paging_complete"]
    run(6, dict(resources=dict(results=dict(products={}))), "search", "unknown")
    run(2, None, "product", "../cart")
    run(2, None, "search", " ")
    run(6, {}, "search", "tyre")
    run(6, page(SAMPLE)[:-8])
    run(6, '<link rel="next" href="?page=2">' + page(SAMPLE))
    run(6, page(SAMPLE).replace('"price": 19.95', '"price": 500, "price": 19.95'))
    run(6, page(SAMPLE), "product", "another-handle")
    run(5, cli.nzfetch.FetchError("timeout"))
    run(4, cli.nzfetch.Blocked("403"))
    assert run(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))["error"]["retry_after"] == "60"


def check_empty():
    empty = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    args = ["search", "unknown"]
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli, "fetch", return_value=empty), redirect_stdout(out):
            assert cli.main([*args, *flags]) == 0, out.getvalue()[:300]
        text = out.getvalue()
        assert "no suggestions listed" in text.lower(), text[:300]
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["retrieved_at"] and data["meta"]["source_url"]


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
    check_empty()
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] suggestions, family prices, omitted options, duplicates and failures")
