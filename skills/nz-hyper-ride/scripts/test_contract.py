#!/usr/bin/env python3
"""Validate Hyper Ride price and variation handling offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import URL, PAGE, fixture
from contract_test import audit_skill


def run(expected, *args, url=URL, page=PAGE):
    with patch.object(cli, "fetch_text", side_effect=[page]) as fetch, redirect_stdout(StringIO()) as out:
        assert cli.main([url, *args, "--json"]) == expected
        if url.startswith(URL + "/") and url.split("/")[-1].isdigit():
            fetch.assert_called_once_with(URL)
        elif url != URL:
            fetch.assert_not_called()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and "latest_data" not in data["meta"]
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    else:
        assert data["meta"]["source_url"] == URL
    return data


def checks():
    url = URL
    for final, code in ((url.rstrip("/") + "/", 0), (url.rstrip("/") + "/maintenance", 6)):
        reply = PAGE.encode(), "text/html", final
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
            data = cli.lookup([URL])
        assert data.get("error", {}).get("code", 0) == code
    page = PAGE.replace('"id": 41', '"id": 41, "n2DSProductCode": "01-23"')
    selected = run(0, url=URL + "/41", page=page)
    assert selected["meta"]["returned"] == 1 and selected["meta"]["total"] == 2
    assert selected["results"][0]["sku"] == "01-23" and selected["results"][0]["option_id"] == 41
    for code in ('"  "', '123', '"�"'):
        option = run(0, url=URL + "/41", page=page.replace('"01-23"', code))["results"][0]
        assert option["price_nzd"] == "65.99" and option["sku"] is None
    run(2, "--variation", "US 7", page=PAGE.replace("Size 7", "US 7 1/2"))
    run(6, page=PAGE.replace("</html>", '<a href="?page=2">Next</a></html>'))
    run(6, page=PAGE.replace("</html>", "Service <b>unavailable</b></html>"))
    run(2, url=URL + "/99")
    run(2, "--variation", "Size 9", url=URL + "/41")
    run(2, "--variation", " ’ ")
    for name, term, other in (("US Womens 11", "Wōmen’s–11", "US Womens 110"),
                              ("Small., Unisex", "small", "Xsmall"),
                              ("US Kids 1", "US 1", "Toddler US 10"),
                              ("US 1", "1", "US 10"), ("US 1", "US 1", "US 1.5")):
        size = PAGE.replace("Size 7", name).replace("Size 9", other)
        result = run(0, "--variation", term, page=size)
        assert [r["variation"] for r in result["results"]] == [name]
    run(6, "--variation", "7", page=PAGE.replace("65.990", "null", 1))
    conflict = PAGE.replace('"salePrice": 100.000', '"salePrice": 50.000')
    assert run(0, page=conflict)["meta"]["skipped"] == ["Size 7"]
    run(6, "--variation", "7", page=conflict)
    duplicate = run(0, page=PAGE.replace('"price":', '"price": 0, "price":', 1))
    assert duplicate["meta"]["skipped"] == ["Size 7"] and duplicate["meta"]["skipped_count"] == 1
    assert [r["variation"] for r in duplicate["results"]] == ["Size 9"]
    run(6, page=PAGE.replace('"id": 42', '"id": 41'))
    paged = PAGE.replace("</html>", '<link rel = "nofollow next" href="?page=2"></html>')
    run(6, page=paged)
    run(6, page=PAGE.replace("</html>", "Temporarily offline</html>"))
    fixture()
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    empty = PAGE[:PAGE.index("var productData")] + "var productData = " + json.dumps(
        dict(sample, options=[])) + ";</script></html>"
    none = run(0, page=empty)
    assert none["results"] == [] and "No options listed" in none["meta"]["note"]
    run(6, page=empty.replace(";</script>", "</script>"))
    run(6, page=empty.replace('"options": []', '"options": [], "error": "failed"'))
    run(6, page=empty.replace('"options": []', '"options": [null], "options": []'))
    run(6, page=empty.replace('"options"', '"other"'))
    run(6, page=empty.replace("</html>", "Unable to load</html>"))
    run(2, "--page", "2")
    for url in (URL + "?a=1", URL + "/../cart", URL.replace("www.", "other.")):
        run(2, url=url)
    run(2, page=PAGE.replace('"package": false', '"package": true'))
    for before, after in (("1001", "9000"), ("NZD", "AUD"), ("</html>", ""), ("productData", "oldData"),
                          ("selectedOption.price", "lastPrice"), ('"price":', '"missing":')):
        run(6, page=PAGE.replace(before, after))
    for before, after in (("65.990", "65.991"), ("65.990", "null"), ('"id": 41', '"id": -1'),
                          (" Size 7", ""), ('"productId": 1001', '"productId": 2')):
        partial = run(0, page=PAGE.replace(before, after, 1))
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["meta"]["skipped"] == ["option 1" if after == "" else "Size 7"]
        assert partial["results"][0]["variation"] == "Size 9"
    quote = PAGE.replace('"priceOnApplication": false', '"priceOnApplication": true', 1)
    assert run(0, page=quote)["results"][0]["price_nzd"] is None
    assert run(0, page=PAGE.replace("Out of Stock", ""))["results"][1]["stock_label"] is None
    single = PAGE[:PAGE.index('},\n    {') + 1] + PAGE[PAGE.index('\n  ]'):]
    assert run(0, page=single.replace(" Size 7", ""))["results"][0]["variation"] is None
    run(6, page="")
    run(4, page=cli.nzfetch.Blocked("403"))
    run(5, page=cli.nzfetch.FetchError("timeout"))
    assert run(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))["error"]["retry_after"] == "30"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["stock labels", "partial results", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
