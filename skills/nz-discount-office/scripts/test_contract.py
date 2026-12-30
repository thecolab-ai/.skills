#!/usr/bin/env python3
"""Exercise Discount Office price and failure cases offline."""
import io
from contextlib import redirect_stdout
from datetime import datetime
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import cli
from smoke_test import PAGE, SEARCH, fixture
from contract_test import audit_skill


def run(expected, *args, page=PAGE, search=SEARCH):
    reply = search if args[0] == "search" else page
    with patch.object(cli, "read_source", side_effect=[reply]), \
            patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 23)
        assert cli.main([*args, "--json"]) == expected
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.BASE + "/")
    assert data["meta"]["retrieved_at"].endswith("Z") and "latest_data" not in data["meta"]
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def checks():
    fixture()
    search = ("search", "toner")
    product = ("product", "sample-toner")
    for query, expected in (("TN–2445", "TN-2445"), ("Ma\u0304ori 500’s", "Māori 500's"),
                            ("“A4”", '"A4"')):
        url = run(0, "search", query)["meta"]["source_url"]
        assert parse_qs(urlsplit(url).query)["q"] == [expected]
    assert "q=%2B&" in run(0, "search", "+")["meta"]["source_url"]
    assert "q=TN%E2%80%932445&" in run(0, "search", "TN–2445", "--literal")["meta"]["source_url"]
    run(2, "search", " ", "--literal")
    run(2, "search", " ’ ")
    bad = {"title": "Bad\ufffd", "handle": "bad-paper"}
    unreadable = run(6, *search, search={"resources": {"results": {"products": [bad]}}})
    assert unreadable["meta"]["skipped"] == ["1 (bad-paper)"]
    good, = SEARCH["resources"]["results"]["products"]
    mixed = {"resources": {"results": {"products": [good, bad, good]}}}
    partial = run(0, *search, search=mixed)
    assert len(partial["results"]) == 1 and partial["meta"]["partial"]
    assert partial["meta"]["skipped_count"] == 2
    assert partial["meta"]["skipped"] == ["2 (bad-paper)", "3 (sample-toner)"]
    middle = '<tr><td>3-4</td><td>\ufffd</td><td>$12.00</td></tr>'
    changed = PAGE.replace("<tr><td>3+", middle + "<tr><td>5+")
    partial = run(0, *product, page=changed)
    assert [r["quantity"] for r in partial["results"][0]["quantity_breaks"]] == ["1-2", "5+"]
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
    assert "quantity 3-4" in partial["meta"]["note"]
    run(6, *product, page=changed.replace("3-4", "4-4"))
    hidden = changed.replace(middle, "<!--" + middle.replace("\ufffd", "$15.00") + "-->")
    run(6, *product, page=hidden)
    assert not run(0, *search)["meta"]["paging_complete"]
    item, = run(0, *product)["results"]
    # A template string in an unrelated script must not swallow the actual listing.
    wrapped = '<script>const tag = "<template>";</script>' + PAGE + '<template></template>'
    assert run(0, *product, page=wrapped)["results"] == [item]
    run(6, *product, page="<template>" + PAGE + "</template>")
    assert item["ex_gst_nzd"] == "20.00" and len(item["quantity_breaks"]) == 2
    markup, structured = PAGE.split('<script type="application/ld+json">')
    single = json.loads(structured.split("</script>")[0])
    single["offers"]["url"] += "?variant=11"
    single["name"] += " - Black"
    other = dict(single, sku="TN002", name="Sample toner - Blue",
                 offers=dict(single["offers"], price="39.00", url=single["offers"]["url"][:-2] + "12"))
    group = {"@type": "ProductGroup", "name": "Sample toner", "hasVariant": [other, single]}
    page = markup + '<script type="application/ld+json">' + json.dumps(group) + '</script></html>'
    assert run(0, *product, page=page)["results"] == [dict(item, title=single["name"])]
    branded = page.replace('"hasVariant"', '"brand":{"name":"Sample Co"}, "hasVariant"')
    branded = branded.replace('"sku": "TN001"', '"sku": "TN001", "gtin13": "0123456789012"')
    variant, = run(0, *product, page=branded)["results"]
    assert variant["brand"] == "Sample Co" and variant["gtin13"] == "0123456789012"
    with patch.object(cli, "read_source", return_value=branded), redirect_stdout(StringIO()) as out:
        assert cli.main(product) == 0
    assert "Brand Sample Co" in out.getvalue() and "GTIN-13 0123456789012" in out.getvalue()
    assert run(0, *product, page=branded.replace("0123456789012", "123"))["results"][0]["gtin13"] is None
    for old, new in (("TN002", "TN001"), (">TN001<", ">TN003<"), ("?variant=11", "?variant=a"),
                     ("sample-toner?", "sample-toner-extra?"), ("variant=11", "variant=11&other=1")):
        run(6, *product, page=page.replace(old, new))
    table = PAGE[PAGE.index('<div id="tieres"'):PAGE.index("</table>") + 8]
    related = '<div class="price--main" data-price>$55.00</div>' + table
    assert run(0, *product, page=PAGE.replace("</html>", related + "</html>"))["results"] == [item]
    simple = PAGE.replace(table, "")
    run(6, *product, page=simple)
    simple = simple[:simple.index('<span class="pt-aslowas-lower">')] + simple[simple.index("</div>"):]
    assert run(0, *product, page=simple)["results"][0]["quantity_breaks"] is None
    blank = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    for flags in (["--json"], []):
        args = ["search", "zzqxxvzz"] + flags
        with patch.object(cli, "read_source", return_value=blank), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No suggestions listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    with patch.object(cli, "read_source", return_value=dict(blank, errors=["unavailable"])), redirect_stdout(io.StringIO()):
        assert cli.main(["search", "example", "--json"]) == 6
    run(2, *search, "--page", "2")
    run(2, "search", " ")
    run(2, "product", "../bad")
    mixed = json.loads(json.dumps(SEARCH))
    mixed["resources"]["results"]["products"].append({})
    assert "positions 2" in run(0, *search, search=mixed)["meta"]["note"]
    old = run(0, *product, page=PAGE.replace("2027-01-02", "2020-01-02"))
    assert "Expired offer" in old["meta"]["note"]
    run(6, *search, search=dict(SEARCH, errors=["unavailable"]))
    run(6, *search, search={})
    run(6, *search, search=dict(blank, nextPage=2))
    run(6, *product, page="")
    for old, new in (("NZD", "AUD"), ("23.00", "24.00"), ("</html>", ""), ("QTY", "PRICE"),
                     ("3+", "4+"), ("3+", "2+"), ("3+", "3-5"), ("2027-01-02", "invalid"),
                     ("TN001", "TN002"), ("$10.00", "$12.00"), ("ex. GST", "inc. GST")):
        run(6, *product, page=PAGE.replace(old, new, 1))
    run(4, *product, page=cli.nzfetch.Blocked("403"))
    run(5, *product, page=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, *product, page=limited)["error"]["retry_after"] == "60"


def check_redirects():
    empty = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_bytes()
    base = cli.BASE + "/search/suggest.json"
    query = "?resources[limit]=5&resources[type]=product&q=zzqxxvzz"
    for final, code in ((base + query, 0), (base, 6), (base + query + "&q=other", 6),
                        (cli.BASE + query, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty, "application/json", final)):
            assert cli.lookup(["search", "zzqxxvzz"]).get("error", {}).get("code", 0) == code


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["price tiers", "GST columns", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
