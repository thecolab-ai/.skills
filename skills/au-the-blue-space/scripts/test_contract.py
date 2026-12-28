#!/usr/bin/env python3
"""Check The Blue Space parsing, failures and common contracts offline."""
import json
from copy import deepcopy
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, PRODUCT, SEARCH, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli, "fetch_json") as fetch:
        for args in (["product", "../cart"], ["search", " "], SEARCH + ["--page", "2"], SEARCH + ["--limit", "11"]):
            assert run(args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [{"resources": {"results": {"products": []}}}, {}]
        assert run(SEARCH)[0] == 0 and run(SEARCH)[0] == 6
        raw = json.dumps({k: SAMPLE[k] for k in ("product", "ajax")})
        for key in ("55050", "handle", "price_min"):
            data = json.loads(raw.replace(key, "0" if key == "55050" else "changed", 1))
            fetch.side_effect = [data, data["ajax"]]
            assert run(PRODUCT)[0] == 6, key
        for key in ("550.50", "600.00", "AUD", "option1", "TEST-1", "product_id"):
            data = json.loads(raw.replace(key, "changed", 1))
            fetch.side_effect = [data, data["ajax"]]
            code, doc = run(PRODUCT)
            assert code == 0 and not doc["meta"]["complete"] and doc["meta"]["partial"]
            assert doc["meta"]["total"] == 2 and doc["meta"]["skipped_count"] == 1
            assert doc["meta"]["skipped"] == ["changed" if key == "TEST-1" else "TEST-1"]
            row, = doc["results"]
            assert row["price_aud"] == "650.00" and row["url"].endswith("variant=12")
        fetch.side_effect = [json.loads(raw.replace("AUD", "USD")), SAMPLE["ajax"]]
        assert run(PRODUCT)[0] == 6
        free = json.loads(raw)
        del free["product"]["updated_at"]
        variant = free["product"]["variants"][0]
        variant.update(price="0.00", compare_at_price="0.00")
        free["ajax"]["price_min"] = 0
        free["ajax"]["variants"][0].update(price=0, compare_at_price=0)
        fetch.side_effect = [free, free["ajax"]]
        code, doc = run(PRODUCT)
        assert doc["meta"]["latest_data"] is None
        assert not code and "selling unit unknown" in doc["meta"]["note"]
        sample = doc["results"][0]
        assert sample["price_aud"] == sample["compare_at_aud"] == "0.00"
        for bad in (None, False, -1, 1):
            free["ajax"]["variants"][0]["price"] = bad
            fetch.side_effect = [free, free["ajax"]]
            code, doc = run(PRODUCT)
            assert not code and doc["meta"]["skipped"] == ["TEST-1"]
            assert [r["price_aud"] for r in doc["results"]] == ["650.00"]
        fetch.side_effect = [SAMPLE, dict(SAMPLE["ajax"], variants=[])]
        assert run(PRODUCT)[0] == 6
        for field in ("ajax", "product"):
            short = deepcopy(SAMPLE)
            short[field]["variants"].pop()
            fetch.side_effect = [short, short["ajax"]]
            code, doc = run(PRODUCT)
            assert not code and doc["meta"]["skipped"] == ["variant 12"]
            assert doc["meta"]["total"] == 2 and doc["results"][0]["sku"] == "TEST-1"
        fetch.side_effect = [SAMPLE, cli.nzfetch.RateLimited("HTTP 429", retry_after="120")]
        code, doc = run(PRODUCT)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(PRODUCT)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(PRODUCT)[0] == 5
        fetch.side_effect = cli.nzfetch.UnexpectedReply("HTTP 404")
        fetch.side_effect.status = 404
        assert run(PRODUCT)[0] == 2


def check_matches():
    assert cli.request(["product", "‘ＥＸＡＭＰＬＥ—vanity’"])[0].handle == "example-vanity"
    for query in ('1/2"', "O'Brien", "¼ turn"):
        assert cli.request(["search", query])[0].query == query
    data = deepcopy(SAMPLE)
    products = data["resources"]["results"]["products"]
    products[0]["variants"] = [
        dict(title="600mm", id=11, url="/products/example-vanity?variant=11&_pos=2"),
        dict(title="900mm", id=12, url="/products/different?variant=12")]
    products.append(dict(handle="broken", title="Bad"))
    with patch.object(cli, "fetch_json") as fetch:
        fetch.return_value = data
        code, doc = run(["search", "“TĒST—1”"])
        assert not code and "?q=TEST-1&" in fetch.call_args.args[0]
        assert doc["meta"]["skipped"] == ["example-vanity option 2", "broken"]
        assert doc["meta"]["skipped_count"] == 2 and doc["meta"]["returned"] == 1
        row, = doc["results"]
        assert row["suggested_options"] == [dict(title="600mm", url=row["url"] + "?variant=11")]
        for bad in ("/products/example-vanity?variant=11&variant=", "other:/products/example-vanity?variant=11"):
            products[0]["variants"][0]["url"] = bad
            code, doc = run(["search", "vanity", "--limit", "2"])
            assert not code and "suggested_options" not in doc["results"][0]
            assert doc["meta"]["skipped_count"] == 3
        products.pop(0)
        assert run(["search", "vanity"])[0] == 6
        assert run(["search", "’"])[0] == 2
        assert run(["search", "a\nb"])[0] == 2
        data["ajax"]["variants"].reverse()
        fetch.side_effect = [data, data["ajax"]]
        code, doc = run(["product", "‘EXĀMPLE‑vanity’"])
        assert not code and doc["meta"]["complete"] and doc["meta"]["returned"] == 2
        data["ajax"]["variants"][0] = None
        fetch.side_effect = [data, data["ajax"]]
        code, doc = run(PRODUCT)
        assert not code and doc["meta"]["skipped"] == ["variant 12"]
        assert doc["results"][0]["sku"] == "TEST-1"


def check_empty_results():
    import io
    from contextlib import redirect_stdout
    page = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    for flags in (["--json"], []):
        with patch.object(cli, "fetch_json", side_effect=[page]), redirect_stdout(io.StringIO()) as out:
            assert cli.main([*SEARCH, *flags]) == 0
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No suggestions listed" in out.getvalue()


def check_redirects():
    body = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_bytes()

    def reply(url, **options):
        path, query = url.split("?")
        reordered = "&".join(reversed(query.split("&")))
        final = path + "/?" + reordered.replace("%5B", "[").replace("%5D", "]")
        return body, "application/json", final

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
        assert run(["search", "ZQXJ982734"])[0] == 0
    for target in (lambda url: url.split("?")[0], lambda url: url.replace("ZQXJ982734", "changed"),
                   lambda url: url.replace("?", "/other?")):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (body, "application/json", target(url))):
            assert run(["search", "ZQXJ982734"])[0] == 6
    # A second array must not silently overwrite evidence of records.
    duplicate = body.replace(b'"products":', b'"products": [{}], "products":', 1)
    for bad in (duplicate, b"", b"<html>Maintenance</html>", json.dumps(dict(json.loads(body), error="offline")).encode()):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (bad, "application/json", url)):
            assert run(["search", "ZQXJ982734"])[0] == 6


if __name__ == "__main__":
    check_matches()
    check_redirects()
    check_empty_results()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["product", "suggestions", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
