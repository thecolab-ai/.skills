#!/usr/bin/env python3
"""Offline coverage for editions, label changes and unavailable feeds."""
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
import io
import json
from unittest.mock import patch

import cli
from smoke_test import DATA, NOW, PAGE, ROOT, fixture
from contract_test import run_contract_test


def run(code, feed=DATA, page=PAGE, args=("game", "example")):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = NOW
        with patch.object(cli, "fetch_json", side_effect=[feed]), \
                patch.object(cli, "fetch_text", side_effect=[page]) as text:
            assert cli.main([*args, "--json"]) == code, out.getvalue()
            if "search" in args:
                text.assert_not_called()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.BASE) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    run(6, dict(DATA, errors=["unavailable"]))
    search = ("search", "example")
    run(6, dict(DATA, errors=["unavailable"]), args=search)
    info = run(0, args=search)["meta"]
    blank = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    run(6, {"resources": {"results": {"products": [], "next": "page2"}}}, args=search)
    run(6, {}, args=search)
    for flags in (["--json"], []):
        args = ["search", "example"] + flags
        with patch.object(cli, "fetch_json", return_value=blank), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No suggestions listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    with patch.object(cli, "fetch_json", return_value=dict(blank, errors=["unavailable"])), redirect_stdout(io.StringIO()):
        assert cli.main(["search", "example", "--json"]) == 6
    assert info["total"] is None and not info["paging_complete"] and "latest_data" not in info
    run(2, args=("search", ""))
    run(2, args=("game", "../example"))
    run(2, args=(*search, "--page", "2"))
    for count, code in ((0, 0), (2, 0), (6, 6)):
        run(code, {"resources": {"results": {"products": DATA["resources"]["results"]["products"] * count}}}, args=search)
    data = run(0)
    assert data["meta"]["latest_data"] is None and data["meta"]["paging_complete"]
    assert data["results"][0]["play_time"] == "45+" and data["results"][0]["ages"] == "9+"
    regular = PAGE.replace("Q3 2027", "").replace("btn--preorder", "").replace("Pre-order", "Add to cart")
    assert run(0, page=regular)["results"][0]["release"] is None
    for bad in ("", PAGE[:-10], PAGE.replace("$42", "$19"), PAGE.replace("Players", "People"),
                PAGE.replace("3-6", ""), PAGE.replace("example", "other"), PAGE.replace("btn--preorder", ""),
                regular.replace("btn--primary", "btn--primary disabled"), PAGE.replace("Pre-order", "Buy now")):
        run(6, page=bad)
    p = DATA["product"]
    variant = dict(p["variants"][0], sku="EXAMPLE-001")
    assert run(0, dict(product=dict(p, variants=[variant])))["results"][0]["sku"] == "EXAMPLE-001"
    old = dict(p, updated_at="2024-01-01T00:00:00Z")
    assert "stale" in run(0, dict(product=old))["meta"]["note"]
    for change in (dict(updated_at="2027-01-01T00:00:00Z"),
                   dict(handle="different"), dict(variants=[]), dict(variants=[dict(price="42.95", price_currency="NZD")])):
        run(6, dict(product=dict(p, **change)))
    run(2, dict(product=dict(p, variants=p["variants"] * 2)))
    run(2, dict(product=dict(p, product_type="Toys")))
    missing = cli.nzfetch.FetchError("404")
    missing.status = 404
    run(2, missing)
    missing.asked_to_wait = True
    run(5, missing)
    run(5, cli.nzfetch.FetchError("timeout"))
    run(4, page=cli.nzfetch.Blocked("403"))
    limited = cli.nzfetch.RateLimited("429", retry_after="20")
    assert run(4, limited, args=search)["error"]["retry_after"] == "20"


def check_suggestions():
    original = run(0, args=("search", "Baldur’s Gate", "--literal"))
    assert "q=Baldur%E2%80%99s+Gate&" in original["meta"]["source_url"]
    run(2, args=("search", " ’ — ", "--literal"))
    item = DATA["resources"]["results"]["products"][0]
    good = dict(item, price_min="12.30", price_max="15.99")
    bad = dict(item, handle="broken", url="/products/different")
    query = ("search", "“Bāldur’s–Gate”")
    feed = {"resources": {"results": {"products": [good, None, bad, item, {"handle": "missing"}]}}}
    result = run(0, feed, args=query)
    assert "q=baldurs+gate&" in result["meta"]["source_url"]
    assert result["meta"]["skipped_count"] == 4 and result["meta"]["returned"] == 1
    assert result["meta"]["skipped"] == ["suggestion 2", "broken", "example", "missing"]
    assert "broken" in result["meta"]["note"]
    assert "currency unconfirmed" in result["meta"]["note"]
    row, = result["results"]
    assert (row["price_min"], row["price_max"]) == ("12.30", "15.99")
    feed["resources"]["results"]["products"] = [dict(good, price_min="23.00")]
    assert "price_min" not in run(0, feed, args=query)["results"][0]
    feed["resources"]["results"]["products"] = [bad]
    run(6, feed, args=query)
    run(2, args=("search", " ’ — "))


def check_redirects():
    url = cli.BASE + "/search/suggest.json?"
    query = "resources[limit]=5&resources[type]=product"
    body = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        for target, code in ((url + query + "&q=rare%20item", 0), (url + query, 6),
                             (url + query + "&q=other", 6), (url + "q=rare+item", 6),
                             (cli.BASE + "/?" + query + "&q=rare+item", 6)):
            fetch.return_value = (body, "application/json", target)
            assert cli.lookup(["search", "rare item"]).get("error", {}).get("code", 0) == code
        for bad in (b"", b"<html>Maintenance</html>",
                    b'{"resources":{"results":{"products":[{}],"products":[]}}}'):
            fetch.return_value = (bad, "application/json", url + query + "&q=rare+item")
            assert cli.lookup(["search", "rare item"]).get("error", {}).get("code", 0) == 6


if __name__ == "__main__":
    check_suggestions()
    check_redirects()
    checks()
    raise SystemExit(run_contract_test(ROOT))
