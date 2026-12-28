#!/usr/bin/env python3
"""Exercise the CLI without any live requests."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture, fixture

ROOT = Path(__file__).resolve().parents[1]


def run(args, responses, code):
    output = StringIO()
    with patch.object(cli, "fetch", side_effect=responses), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z")
    assert result["meta"]["source_url"].startswith(cli.BASE + "/")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    sample = fixture()
    search = ["search", "kibble"]
    product = ["product", "sample-kibble"]
    assert run(search, [sample["search"]], 0)["meta"]["paging_complete"] is False
    result = run(product, [sample["detail"], sample["ajax"]], 0)
    assert result["meta"]["latest_data"] is None
    assert all(r["updated_at"] is None for r in result["results"])
    assert result["meta"]["total"] == 2
    for code in ("TEST/M", "0012345678905"):
        exact = run(product + ["--code", code], [sample["detail"], sample["ajax"]], 0)
        assert exact["meta"]["variants_checked"] == 2 and exact["meta"]["total"] == 1
        assert exact["results"][0]["sku"] == "TEST/M"
    for code in ("test/m", "12345678905", "wrong"):
        run(product + ["--code", code], [sample["detail"], sample["ajax"]], 2)
    run(product + ["--code", " "], [], 2)
    run(["product", "../wrong"], [], 2)
    run(["search", " "], [], 2)
    run(["search", "test", "--page", "2"], [], 2)
    empty = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    result = run(search, [empty], 0)
    assert result["results"] == [] and "No suggestions listed" in result["meta"]["scope"]
    with patch.object(cli, "fetch", return_value=empty), redirect_stdout(StringIO()) as out:
        assert cli.main(search) == 0 and "No suggestions listed" in out.getvalue()
    run(search, [{}], 6)
    run(product, [cli.nzfetch.UnexpectedReply("HTTP 404")], 6)
    run(product, [sample["detail"], cli.nzfetch.FetchError("timeout")], 5)
    run(search, [cli.nzfetch.Blocked("blocked")], 4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
    assert run(search, [limited], 4)["error"]["retry_after"] == "20"

    def partial(detail, ajax, missing):
        data = run(product, [detail, ajax], 0)
        info = data["meta"]
        assert info["partial"] and info["skipped_count"] == 1 and info["returned"] == 1
        assert info["skipped"][0]["label"] == missing
        assert data["results"][0]["variant"] == ("3kg" if missing == "8kg" else "8kg")
        code = "TEST/M" if missing == "3kg" else "TEST/L"
        failed = run(product + ["--code", code], [detail, ajax], 6)
        assert failed["meta"]["skipped_count"] == 1
        assert "Exact code match" not in failed["meta"]["scope"]

    for field, value in (("price", 9996), ("available", "false"), ("id", 22), ("title", None), ("barcode", "999"), ("sku", "different")):
        bad = deepcopy(sample["ajax"])
        bad["variants"][0][field] = value
        if field == "id":
            # Both rows now point at 22, leaving no unambiguous pair.
            run(product, [sample["detail"], bad], 6)
        else:
            partial(sample["detail"], bad, "8kg")
    for field, value in (("price_currency", "NZD"), ("price", "99")):
        bad = deepcopy(sample["detail"])
        bad["product"]["variants"][0][field] = value
        partial(bad, sample["ajax"], "3kg")
    for value in ("", None, 0, False, [], {}):
        bad = deepcopy(sample["detail"])
        bad["product"]["variants"][0]["compare_at_price"] = value
        if value in ("", None):
            assert run(product, [bad, sample["ajax"]], 0)["meta"]["returned"] == 2
        else:
            partial(bad, sample["ajax"], "3kg")
    for field, value in (("selling_plan_id", 9), ("selling_plan_group_id", "x"), ("price", 7841),
                         ("per_delivery_price", 0), ("price_adjustments", []), ("compare_at_price", 1)):
        bad = deepcopy(sample["ajax"])
        bad["variants"][0]["selling_plan_allocations"][0][field] = value
        partial(sample["detail"], bad, "8kg")
    bad = deepcopy(sample["ajax"])
    bad["variants"][0]["selling_plan_allocations"].pop()
    partial(sample["detail"], bad, "8kg")
    bad["selling_plan_groups"] = []
    for row in bad["variants"]:
        row["selling_plan_allocations"] = []
    assert run(product, [sample["detail"], bad], 0)["results"][0]["autoship"] == []
    bad["variants"][0]["requires_selling_plan"] = True
    partial(sample["detail"], bad, "8kg")
    sample["ajax"]["variants"].pop()
    partial(sample["detail"], sample["ajax"], "3kg")


def check_listings():
    sample = fixture()
    search = sample["search"]
    items = search["resources"]["results"]["products"]
    items[0]["available"] = False
    empty = {"resources": {"results": {"products": []}}}
    query = ["search", "Hīll’s–Diet"]
    result = run(query, [empty, search], 0)
    assert "q=hills+diet&" in result["meta"]["source_url"]
    assert result["results"][0]["storefront_available"] is False
    run(["search", " ’ "], [], 2)
    run(query, [dict(empty, error="offline")], 6)
    run(query, [dict(search, error="offline")], 6)
    with patch.object(cli, "fetch", return_value=search), redirect_stdout(StringIO()) as out:
        assert cli.main(query) == 0 and "Product availability flag False" in out.getvalue()
    items.append({"title": "Bad handle", "handle": "../outside"})
    mixed = run(query, [search], 0)
    assert mixed["meta"]["skipped"][0]["label"] == "Bad handle" and mixed["meta"]["skipped_count"] == 1
    assert len(mixed["results"]) == 1
    items.append(dict(items[0]))
    failed = run(query, [search], 6)
    assert failed["meta"]["skipped_count"] == 3 and "No suggestions" not in failed["meta"]["scope"]
    product = ["product", "sample-kibble"]
    detail, ajax = sample["detail"], sample["ajax"]
    detail["product"]["variants"][0]["compare_at_price"] = "111.25"
    ajax["variants"][1]["compare_at_price"] = 11125
    data = run(product, [detail, ajax], 0)
    assert [r["compare_at_aud"] for r in data["results"]] == ["111.25", None]
    assert data["results"][0]["one_time_aud"] == "99.95"
    ajax["variants"].append({"title": "Mystery pack"})
    with patch.object(cli, "fetch", side_effect=[detail, ajax]), redirect_stdout(StringIO()) as out:
        assert cli.main(product) == 0
    assert all(t in out.getvalue() for t in ("Compare-at AUD 111.25", "Skipped 1", "Mystery pack"))
    ajax["variants"].pop()
    ajax["variants"][1]["compare_at_price"] = 11124
    assert run(product, [detail, ajax], 0)["meta"]["skipped"][0]["label"] == "3kg"
    ajax["variants"].pop(0)
    run(product, [detail, ajax], 6)


def check_damaged_codes():
    sample = fixture()
    detail, ajax = sample["detail"], sample["ajax"]
    product = ["product", "sample-kibble"]
    items = detail["product"]["variants"]
    items[0]["barcode"] = ajax["variants"][1]["barcode"] = 0
    run(product + ["--code", "0"], [detail, ajax], 6)
    items.insert(0, {"title": "Missing ID"})
    items[1]["price"] = "broken"
    info = run(product, [detail, ajax], 0)["meta"]
    assert [(s["row"], s["label"]) for s in info["skipped"]] == [(1, "Missing ID"), (2, "3kg")]


def check_redirects():
    body = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_bytes()

    def reply(url, **options):
        path, query = url.split("?")
        reordered = "&".join(reversed(query.split("&")))
        final = path + "/?" + reordered.replace("%5B", "[").replace("%5D", "]")
        return body, "application/json", final

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
        assert cli.lookup(["search", "ZQXJ982734"]).get("error", {}).get("code", 0) == 0
    for target in (lambda url: url.split("?")[0], lambda url: url.replace("ZQXJ982734", "changed"),
                   lambda url: url.replace("?", "/other?")):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (body, "application/json", target(url))):
            assert cli.lookup(["search", "ZQXJ982734"]).get("error", {}).get("code", 0) == 6
    # A second array must not silently overwrite evidence of records.
    duplicate = body.replace(b'"products":', b'"products": [{}], "products":', 1)
    for bad in (duplicate, b"", b"<html>Maintenance</html>", json.dumps(dict(json.loads(body), error="offline")).encode()):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (bad, "application/json", url)):
            assert cli.lookup(["search", "ZQXJ982734"]).get("error", {}).get("code", 0) == 6


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(ROOT)
    if report["ok"]:
        check_cli()
        check_listings()
        check_damaged_codes()
        report["checks"].extend(["variants", "suggestions", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
