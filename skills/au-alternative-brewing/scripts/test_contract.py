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
URL = cli.PRODUCT + "demo"


def run(code, *args, data=SAMPLE, body=None, response=None, final=None):
    if body is None:
        body = (f'<link rel="canonical" href="{URL}"><script>Shopify.currency = {{"active":"AUD"}};</script>'
                '<script type="application/ld+json">' + json.dumps(data["page"]) + "</script></html>")
    if response is None:
        response = {"product": data["feed"]}
    out = io.StringIO()

    def fetch(url, **kwargs):
        is_json = kwargs["expect_json"]
        value = response if is_json else body
        if isinstance(value, Exception):
            raise value
        raw = json.dumps(value) if is_json else value
        return raw.encode(), "application/json" if is_json else "text/html", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(out):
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
    assert a["sku"] == "TEST01" and a["price_aud"] == "1025.00" and a["option"] == "Red"
    assert b["sku"] == "TEST02" and b["price_aud"] == "38.50" and b["offer_flag"] == "OutOfStock"
    assert run(0, "product", "demo", "--find", "blue")["results"] == [b]
    assert run(0, "product", "demo", "--find", "test01")["results"] == [a]
    for change in ({"price": "28"}, {"priceCurrency": "NZD"}, {"availability": "https://schema.org/Unknown"},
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
    assert reply["meta"]["latest_data"] is None and a["updated_at"] is None
    for change in ({"price_currency": "EUR"},
                   {"product_id": 9}, {"price": "38.00"}, {"title": "Another option"}):
        bad = deepcopy(SAMPLE)
        bad["feed"]["variants"][0].update(change)
        assert run(0, "product", URL, data=bad)["results"] == [b]
    search = dict(resources=dict(results=dict(products=SAMPLE["suggestions"])))
    found = run(0, "search", "demo", response=search)
    assert len(found["results"]) == 2 and found["meta"]["partial"] and not found["meta"]["paging_complete"]
    run(6, "search", "unknown", response=dict(resources=dict(results={})))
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


def check_details():
    sample = deepcopy(SAMPLE)
    sample["feed"].update(vendor="Example", product_type="Grinders")
    variant = sample["feed"]["variants"][0]
    variant.update(title="350ml / Red", sku="AB-123", compare_at_price="1200.00", compare_at_price_currency="AUD")
    sample["page"]["offers"][1].update(name=variant["title"], sku=variant["sku"])
    assert [r["sku"] for r in run(0, "product", "demo", "--find", "-", data=sample)["results"]] == ["AB-123"]
    run(2, "product", "demo", "--find", "TEST-", data=sample)
    for query in ("“ĀB–123”", "350ml red"):
        doc = run(0, "product", "demo", "--find", query, data=sample)
        red, = doc["results"]
        assert red["compare_at_price_aud"] == "1200.00" and red["price_aud"] == "1025.00"
        assert doc["meta"]["vendor"] == "Example" and doc["meta"]["product_type"] == "Grinders"
    variant["compare_at_price_currency"] = "EUR"
    sample["page"]["offers"][0]["url"] = "/products/demo?variant=99"
    doc = run(0, "product", "demo", data=sample)
    assert doc["results"][0]["compare_at_price_aud"] is None
    assert doc["meta"]["skipped"][0]["name"] == "Blue" and doc["meta"]["skipped_count"] == 1
    assert doc["meta"]["unmatched_offers"] == [{"position": 1, "name": "Blue", "sku": "TEST02"}]
    sample["suggestions"][0].update(vendor="Example", type="Grinders")
    sample["suggestions"][1]["url"] = "/bad"
    response = dict(resources=dict(results=dict(products=sample["suggestions"])))
    assert "q=m47-phoenix&" in run(0, "search", "M47-Phoenix", response=response)["meta"]["source_url"]
    doc = run(0, "search", "“Cōffee–Grinder”", response=response)
    assert "q=coffee+grinder&" in doc["meta"]["source_url"]
    assert doc["results"][0]["vendor"] == "Example" and doc["results"][0]["product_type"] == "Grinders"
    assert doc["meta"]["skipped"][0]["name"] == "Test Mini"
    run(2, "search", "&quot;")
    run(2, "product", "demo", "--find", " ’ ")


def check_empty():
    raw = (ROOT / "tests/fixtures/empty.json").read_bytes()
    reply = json.loads(raw)
    url = cli.ROOT + "search/suggest.json?q=zqxv987654&resources%5Btype%5D=product&resources%5Blimit%5D=10"
    for target in (cli.ROOT, url.replace("q=zqxv987654&", ""), url.replace("zqxv987654", "other")):
        run(6, "search", "zqxv987654", response=reply, final=target)
    run(6, "product", URL, final=URL)
    run(6, "search", "zqxv987654", response=dict(reply, error="outage"))
    run(6, "search", "zqxv987654", response=dict(reply, next="page2"))
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "application/json", url)):
            assert cli.main(["search", "zqxv987654"] + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No suggestions listed" in out.getvalue()


if __name__ == "__main__":
    check_details()
    check_empty()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] suggestions, variants, filters, conflicting offers and failures")
