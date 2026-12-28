#!/usr/bin/env python3
"""Offline two-shop tests including partial suggestions and upstream failures."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, ROOT, fixture
from contract_test import audit_skill


def check(args, replies, code=0):
    with patch.object(cli, "fetch_store", side_effect=replies), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(tuple(f"https://{host}/" for _, host in cli.SHOPS))
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def scenarios():
    fixture()
    search = ["search", "pram"]
    compare = ["compare", "sample-pram", "sample-pram-bundle"]
    empty = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    check(search, [dict(SAMPLE["search"], errors=["outage"]), empty], 6)
    check(compare, [SAMPLE["village"], dict(SAMPLE["kingdom"], error="outage")], 6)
    bad = deepcopy(SAMPLE["village"])
    bad["product"]["id"] = True
    for variant in bad["product"]["variants"]:
        variant["product_id"] = True
    check(compare, [bad, SAMPLE["kingdom"]], 6)
    result = check(search, [empty, SAMPLE["search"]])
    assert not result["meta"]["paging_complete"]
    assert result["results"][0]["shop"] == "Baby Kingdom"
    assert result["meta"]["sources"][0]["returned"] == 0
    assert "No suggestions listed by Baby Village" in result["meta"]["scope"]
    check(search, [empty, {}], 6)
    check(search + ["--page", "2"], [], 2)
    check(["compare", "x", "../wrong"], [], 2)
    left, right = SAMPLE["village"], SAMPLE["kingdom"]
    result = check(compare, [left, right])
    assert result["meta"]["total"] == 4 and result["meta"]["paging_complete"]
    assert all("latest_data" not in src for src in result["meta"]["sources"])
    undated = deepcopy(right)
    del undated["product"]["updated_at"]
    del undated["product"]["variants"][0]["updated_at"]
    assert all(r["updated_at"] is None for r in result["results"])
    assert check(compare, [left, undated])["results"] == result["results"]
    check(compare, [left, left], 6)
    check(compare, [left, cli.nzfetch.FetchError("offline")], 5)
    check(compare, [cli.nzfetch.Blocked("403")], 4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(compare, [left, limited], 4)["error"]["retry_after"] == "120"
    for field, value in (("price_currency", "NZD"), ("price", "100"), ("id", 21), ("product_id", 202),
                         ("barcode", 123456789)):
        changed = deepcopy(right)
        changed["product"]["variants"][0][field] = value
        if field == "id":  # both rows now claim the same variant
            check(compare, [left, changed], 6)
            continue
        data = check(compare, [left, changed])
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["total"] == 4 and data["meta"]["returned"] == 3
        issue, = data["meta"]["skipped"]
        assert (issue["name"], issue["position"], issue["shop"]) == ("Black", 1, "Baby Kingdom")
        assert data["results"][0]["shared_barcode"] is None
        assert data["results"][-1]["variant"] == "Green"
    for count in (0, 125):
        changed = deepcopy(right)
        changed["product"]["variants"] *= count
        check(compare, [left, changed], 6)


def prices_and_queries():
    search = ["search", "Bāby’s—Pram"]
    sample = deepcopy(SAMPLE["search"])
    products = sample["resources"]["results"]["products"]
    products[0].update(price_min="19.00", price_max="100.00")
    products.extend([dict(title="Bad range", handle="range", price_min="50.00", price_max="5.00"),
                     dict(title="Bad link", handle="../link"), None])
    data = check(search, [sample, SAMPLE["search"]])
    assert "q=babys+pram&" in data["meta"]["source_url"]
    assert data["results"][0]["price_min"] == "19.00" and data["results"][0]["price_max"] == "100.00"
    assert data["results"][1]["handle"] == "range" and "price_max" not in data["results"][1]
    assert data["meta"]["skipped_count"] == 3 and data["meta"]["sources"][0]["skipped_count"] == 3
    assert [s["name"] for s in data["meta"]["skipped"]] == ["Bad range", "Bad link", "suggestion 4"]
    assert "no currency" in data["meta"]["scope"]
    out = io.StringIO()
    with patch.object(cli, "fetch_store", side_effect=[sample, SAMPLE["search"]]), redirect_stdout(out):
        assert cli.main(search) == 0
    assert "Listed range 19.00 to 100.00" in out.getvalue() and "Bad range" in out.getvalue()
    check(["search", "‘—’"], [], 2)
    del products[:2]  # Leave only the invalid handle and non-object.
    check(search, [sample], 6)
    compare = ["compare", "sample-pram", "sample-pram-bundle"]
    left = deepcopy(SAMPLE["village"])
    variants = left["product"]["variants"]
    variants[0].update(compare_at_price="1200.00", compare_at_price_currency="AUD")
    variants.append(dict(variants[1]))
    data = check(compare, [left, SAMPLE["kingdom"]])
    assert data["meta"]["skipped_count"] == 2
    assert data["results"][0]["compare_at_price_aud"] == "1200.00"
    assert data["results"][1]["shared_barcode"] is True
    out = io.StringIO()
    with patch.object(cli, "fetch_store", side_effect=[left, SAMPLE["kingdom"]]), redirect_stdout(out):
        assert cli.main(compare) == 0
    assert "Green" in out.getvalue() and "Compare-at AUD 1200.00" in out.getvalue()
    empty = {"resources": {"results": {"products": []}}}
    products[:] = [dict(title="Bad link", handle=" sample-pram")]
    data = check(search, [sample, SAMPLE["search"]])
    assert data["meta"]["partial"] and len(data["results"]) == 1
    assert "No suggestions listed" not in data["meta"]["scope"]
    check(search, [sample, empty], 6)
    variants[:] = [variants[0]]
    variants[0]["compare_at_price_currency"] = "USD"
    assert check(compare, [left, SAMPLE["kingdom"]])["results"][0]["compare_at_price_aud"] is None
    variants[0]["price_currency"] = "USD"
    data = check(compare, [left, SAMPLE["kingdom"]])
    assert len(data["results"]) == 2 and data["results"][0]["shared_barcode"] is None
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (
            json.dumps(empty).encode(), "application/json", url)) as fetch:
        assert cli.run(search)["results"] == []
        assert "Bot" in fetch.call_args.kwargs["headers"]["User-Agent"]


def check_empty():
    empty = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    check(["search", "pram"], [dict(empty, errors=["maintenance"])], 6)
    check(["search", "pram"], [empty, dict(empty, next="page2")], 6)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
            json.dumps(empty).encode(), "application/json", "https://www.babyvillage.com.au/search/suggest.json")):
        assert cli.run(["search", "pram"])["error"]["code"] == 6
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli, "fetch_store", return_value=empty), redirect_stdout(out):
            assert cli.main(["search", "zxqv839274", *flags]) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No suggestions listed" in out.getvalue()


def missing_handle():
    args = ["compare", "sample-pram", "unknown"]
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    result = check(args, [SAMPLE["village"], missing], 2)
    assert result["meta"]["publisher"] == "Baby Kingdom" and "handle" in result["error"]["message"]
    check(["search", "pram"], [missing], 6)
    missing.asked_to_wait = True
    check(args, [missing], 6)


def optional_range():
    sample = deepcopy(SAMPLE["search"])
    product = sample["resources"]["results"]["products"][0]
    for fields in (dict(price_min="1.00"), dict(price_min=None, price_max=None),
                   dict(price_min="12.00", price_max="1.00")):
        product.update(fields)
        data = check(["search", "pram"], [sample, SAMPLE["search"]])
        assert len(data["results"]) == 2 and "price_min" not in data["results"][0]
        assert data["meta"]["skipped"][0]["kind"] == "price range"


def optional_reference():
    left = deepcopy(SAMPLE["village"])
    for row in left["product"]["variants"]:
        row.update(compare_at_price_currency="AUD", compare_at_price="bad")
    data = check(["compare", "sample-pram", "sample-pram-bundle"], [left, SAMPLE["kingdom"]])
    assert data["meta"]["total"] == data["meta"]["returned"] == 4
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 2
    assert all(x["kind"] == "reference price" for x in data["meta"]["skipped"])
    assert data["results"][0]["compare_at_price_aud"] is None
    assert data["results"][0]["price_aud"] == "1049.00"
    assert [r["shared_barcode"] for r in data["results"]] == [True, False, True, None]


if __name__ == "__main__":
    optional_range()
    optional_reference()
    check_empty()
    missing_handle()
    report = audit_skill(ROOT)
    if report["ok"]:
        scenarios()
        prices_and_queries()
        report["checks"].append("suggestions, two retailers, barcodes, failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
