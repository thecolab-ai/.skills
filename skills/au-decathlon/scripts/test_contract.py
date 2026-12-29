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
from smoke_test import check_fixture, XML, SAMPLE

ROOT = Path(__file__).resolve().parents[1]


def run(args, responses, code):
    output = StringIO()
    with patch.object(cli, "fetch", side_effect=responses), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z")
    assert result["meta"]["source_url"].startswith(cli.ROOT + "/")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    categories = ["categories", "sample"]
    category = ["category", "/c/sample.html", "--query", "SHIRT"]
    product = ["product", cli.ROOT + "/p/sample-shirt-120.html"]
    index = run(categories, [XML], 0)
    assert index["results"][0]["lastmod"].endswith("Z")
    missing = XML.replace("<lastmod>2026-01-03T11:19:30.063Z</lastmod>", "")
    data = run(categories, [missing], 0)
    assert data["results"][0]["lastmod"] is None and data["meta"]["unknown_lastmod"] == 1
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 0
    other = missing[missing.index("<url>"):missing.index("</url>")+6].replace("sample", "misc")
    mixed = XML.replace("</urlset>", other + "</urlset>")
    assert run(categories, [mixed], 0)["meta"]["checked"] == 2
    for extra, count in ((other + other, 2), (other.replace("/c/misc", "/c/../misc"), 1),
                         ("<url/>", 1), (other.replace("</url>", "<loc>bad</loc></url>"), 1)):
        result = run(categories, [XML.replace("</urlset>", extra + "</urlset>")], 0)
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == count
        assert result["meta"]["returned"] == 1 and result["meta"]["checked"] == count + 1
    run(["categories", "unknown"], [XML], 2)
    run(categories, [XML.replace("2026-", "2099-")], 6)
    run(categories, [XML[:-15]], 6)
    run(["category", "https://invalid.example/c/sample.html"], [], 2)
    run(["product", "/p/../test.html"], [], 2)
    run(category + ["--page", "2"], [], 2)
    preview = body(SAMPLE["category"], cli.ROOT + category[1])
    info = run(category, [preview], 0)["meta"]
    assert info["checked"] == 2 and info["returned"] == 1
    assert info["total"] is None and not info["paging_complete"]
    run(category[:-1] + ["unknown"], [preview], 2)
    run(category, [preview.replace("seoProducts", "changed")], 6)
    empty = deepcopy(SAMPLE["category"])
    empty.update(seoProducts=[], seoProductCount=0)
    run(category, [body(empty, cli.ROOT + category[1])], 6)
    # Zeros in the page's hidden data are not a displayed "no products" notice.
    empty["category"]["numberOfProducts"] = 0
    for asked in (category, category[:2]):
        result = run(asked, [body(empty, cli.ROOT + category[1])], 6)
        assert "does not say" in result["error"]["message"]
    run(category, [preview.replace('{"props"', '{"error": "timed out", "props"')], 6)
    for damage in ("<a class='next' href='?page=2'>2</a>", "<p>Unable to load products</p>", "<table><tr>"):
        run(category, [body(empty, cli.ROOT + category[1]).replace("</html>", damage + "</html>")], 6)
    page = body(SAMPLE["product"], product[1])
    assert run(product, [page], 0)["meta"]["total"] == 2
    accented = product[1].replace("shirt", "shïrt")
    encoded = product[1].replace("shirt", "sh%C3%AFrt")
    for requested, canonical in [(accented, encoded), (encoded, accented)]:
        props = json.loads(json.dumps(SAMPLE["product"]).replace("shirt", "shïrt"))
        with patch.object(cli, "fetch", return_value=body(props, canonical)) as fetch:
            data = cli.lookup(["product", requested])
            fetch.assert_called_once_with(encoded)
            assert data["meta"]["model_id"] == "120" and len(data["results"]) == 2
    for slug in ("%2F", "%3F", "%252F", "%23", "%FF", "%00", "%2e%2e"):
        run(["product", product[1].replace("shirt", slug)], [], 2)
    listing = deepcopy(SAMPLE["category"])
    listing["seoProducts"][0]["url"] = accented.removeprefix(cli.ROOT)
    listing["seoProducts"].append({"name": "Bad", "url": "/p/x%2Fy.html", "currency": "AUD", "price": 5})
    mixed = body(listing, cli.ROOT + category[1])
    data = run(category[:2], [mixed], 0)
    assert data["results"][0]["url"] == encoded and len(data["results"]) == 2
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
    assert data["meta"]["checked"] == 3 and data["meta"]["skipped"][0]["position"] == 3
    run(category[:-1] + ["unknown"], [mixed], 6)
    listing["seoProducts"][2]["url"] = encoded.removeprefix(cli.ROOT)
    data = run(category[:2], [body(listing, cli.ROOT + category[1])], 0)
    assert data["meta"]["skipped_count"] == 2 and len(data["results"]) == 1
    for value in (None, "NO_EAN", " ", "unknown"):
        missing = deepcopy(SAMPLE["product"])
        item = missing["product"]["items"][0]
        if value is None:
            del item["ean"]
        else:
            item["ean"] = value
        result = run(product, [body(missing, product[1])], 0)
        assert result["meta"]["returned"] == 2 and result["results"][0]["ean"] is None
    for field in ("currentPrice", "partnerName", "modelId", "size", "currency", "desactivated"):
        damaged = deepcopy(SAMPLE["product"])
        del damaged["product"]["items"][1][field]
        result = run(product, [body(damaged, product[1])], 0)
        m = result["meta"]
        assert m["returned"] == 1 and m["checked"] == m["total"] == 2
        assert m["partial"] and not m["paging_complete"] and m["skipped_count"] == 1
        assert m["skipped"][0]["position"] == 2 and result["results"][0]["size"] == "S"
    run(product, [page[:-8]], 6)
    run(product, [preview], 6)
    for key, value in (("currentPrice", 0), ("partnerName", "Other"), ("desactivated", None),
                       ("currency", "EUR"), ("itemId", "11"), ("modelId", "123")):
        bad = deepcopy(SAMPLE["product"])
        bad["product"]["items"][0][key] = value
        run(product, [body(bad, product[1])], 6)
    run(product, [cli.nzfetch.UnexpectedReply("HTTP 404")], 6)
    run(product, [cli.nzfetch.FetchError("timeout")], 5)
    run(category, [cli.nzfetch.Blocked("blocked")], 4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
    assert run(categories, [limited], 4)["error"]["retry_after"] == "20"


def body(props, url):
    data = {"props": {"pageProps": dict(props, seoMetaInfo={"canonicalHref": url})}}
    return '<script id="__NEXT_DATA__" type="application/json">' + json.dumps(data) + '</script></html>'


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    report = audit_skill(ROOT)
    if report["ok"]:
        check_cli()
        report["checks"].extend(["sitemap", "previews", "offers", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
