#!/usr/bin/env python3
"""Offline store data, page boundaries and command failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
PINK, KWILA = FIX["items"]
SKU = ["sku", "7113170"]
SEARCH = ["search", "decking", "--page", "2"]


def check(args, replies, code=0, page=FIX["page"]):
    out = io.StringIO()
    with patch.object(cli, "fetch_json", side_effect=replies), \
            patch.object(cli, "fetch_text", return_value=page), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith(cli.SITE)
    assert meta["publisher"] == cli.OWNER
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"]
    return data


def check_fixtures():
    # A conflicting price must not silently overwrite the previous amount.
    body = json.dumps([PINK]).replace('"price":', '"price": "1", "price":', 1)
    with patch.object(cli, "fetch_text", side_effect=[body, FIX["page"]]):
        assert cli.run(SKU)["error"]["code"] == 6
    sku = check(SKU, [[PINK]])
    assert sku["meta"]["latest_data"] == "2026-12-10T02:20:13+00:00"
    unmodified_page = FIX["page"].split('<meta property="article:modified_time"')[0] + "</html>"
    sku_unmod = check(SKU, [[PINK]], page=unmodified_page)
    assert sku_unmod["meta"]["latest_data"] is None
    assert sku_unmod["results"][0]["product_page_modified"] is None
    with patch.object(cli, "fetch_json", side_effect=[[PINK]]), \
            patch.object(cli, "fetch_text", return_value=unmodified_page), \
            redirect_stdout(io.StringIO()) as text_out:
        assert cli.main(SKU) == 0
    assert "not published" in text_out.getvalue() and "None" not in text_out.getvalue()
    dup_mod = FIX["page"].replace("</html>", '<meta property="article:modified_time" content="2026-12-11T00:00:00+00:00" /></html>')
    check(SKU, [[PINK]], 6, page=dup_mod)
    row = sku["results"][0]
    assert row["price_nzd"] == "130.94" and row["unit"] == "Each" and row["is_in_stock"]
    assert row["sku"] == "7113170" and row["includes_gst"] is True
    end = [dict(KWILA, id=i) for i in range(21, 28)]
    result = check(SEARCH, [FIX["counts"], end])
    assert result["meta"]["paging_complete"] and result["meta"]["total"] == 27
    assert not result["meta"]["complete"] and result["meta"]["returned"] == 7
    row = result["results"][0]
    assert row["unit"] == "Lineal meter" and row["price_nzd"] == "9.30" and not row["is_in_stock"]
    first = check(SEARCH[:2], [FIX["counts"], [dict(KWILA, id=i) for i in range(1, 21)]])
    assert first["meta"]["next_page"] == 2 and not first["meta"]["paging_complete"]
    assert result["meta"]["stock_status_counts"] == {"instock": 24, "outofstock": 3, "onbackorder": 0}
    assert result["meta"]["search_term"] == "decking"
    broken = [dict(end[0], price_html="bad", name="Odd &amp; broken"), None, *end[2:]]
    partial = check(SEARCH, [FIX["counts"], broken])
    meta = partial["meta"]
    assert meta["skipped"] == 2 and meta["skipped_names"] == ["Item 21 Odd & broken", "Item 22"]
    assert meta["paging_complete"] and not meta["complete"] and meta["next_page"] is None
    assert meta["returned"] == 5 and meta["total"] == 27 and "Skipped 2" in meta["note"]
    assert partial["results"] == result["results"][2:]
    check(SEARCH, [FIX["counts"], [None] * 7], 6)
    page_one = [dict(KWILA, id=i) for i in range(1, 20)] + [None]
    assert check(SEARCH[:2], [FIX["counts"], page_one])["meta"]["next_page"] == 2
    labelled = dict(end[-1], categories=[{"name": "Paint &amp; Stain"}])
    with patch.object(cli, "fetch_json", side_effect=[FIX["counts"], broken[:-1] + [labelled]]), \
            redirect_stdout(io.StringIO()) as output:
        assert cli.main(SEARCH) == 0
    for word in ("Paint & Stain", "in stock 24", "out of stock 3", "on backorder 0", "Skipped 2", "Odd & broken"):
        assert word in output.getvalue()
    check(SEARCH, [FIX["counts"], end[:-1]], 6)
    check(SEARCH, [FIX["counts"], end[:-1] + [end[0]]], 6)
    # A skipped price must not hide a duplicate or a backwards page.
    for bad_id in (21, 19):
        check(SEARCH, [FIX["counts"], end[:-1] + [dict(end[-1], id=bad_id, price_html="")]], 6)
    # Optional category metadata cannot invalidate a verified SKU and price.
    uncategorised = check(SKU, [[dict(PINK, categories=1)]])
    assert uncategorised["results"] == sku["results"]
    check(SEARCH, [{"stock_status_counts": []}], 6)
    check(SKU, [None], 6)
    check(SKU, [[KWILA]], 2)
    check(SKU, [[PINK]], 6, page=FIX["page"].replace("2026-", "2999-"))
    check(SKU, [[PINK]], 6, page="<html></html>")
    for changed in ({"is_in_stock": False}, {"price_html": PINK["price_html"].replace("uom", "changed")},
                    {"prices": dict(PINK["prices"], currency_code="AUD")},
                    {"prices": dict(PINK["prices"], price="900")}, {"sku": None}):
        check(SKU, [[dict(PINK, **changed)]], 6)
    check(["search", " "], [], 2)
    check(["sku", "abc,def"], [], 2)
    check(["search", "x", "--unknown"], [], 2)
    check(SKU, [cli.nzfetch.Blocked("blocked")], 4)
    check(SKU, [cli.nzfetch.FetchError("unavailable")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert check(SKU, [limited], 4)["retry_after"] == "60"


def check_empty():
    # Public search and SKU zzzzxq097 both returned the same empty product array.
    counts = json.loads((ROOT / "tests/fixtures/empty-counts.json").read_text())
    products = json.loads((ROOT / "tests/fixtures/empty-products.json").read_text())
    count_url = cli.PRODUCTS + "/collection-data/?calculate_stock_status_counts=true&search=red%20wood"
    page_url = cli.PRODUCTS + "?page=1&per_page=20&order=asc&orderby=id&search=red+wood"
    for first, last, code in ((count_url, page_url, 0), (count_url.split("?")[0], page_url, 6),
                              (count_url, page_url.split("&search")[0], 6),
                              (count_url, page_url.replace("page=1", "page=2"), 6),
                              (count_url, page_url + "&search=other", 6)):
        replies = [(json.dumps(counts).encode(), "application/json", first), (b"[]", "application/json", last)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            assert cli.run(["search", "red wood"]).get("error", {}).get("code", 0) == code
    for body, final in ((b"[]", cli.PRODUCTS), (b"", cli.PRODUCTS + "?sku=7113170")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", final)):
            assert cli.run(SKU)["error"]["code"] == 6
    for args, replies in ((SKU, [products]), (SEARCH[:2], [counts, products])):
        for flags in (["--json"], []):
            with patch.object(cli, "fetch_json", side_effect=replies), redirect_stdout(io.StringIO()) as out:
                assert cli.main([*args, *flags]) == 0
            assert "No products listed" in out.getvalue()
            if flags:
                data = json.loads(out.getvalue())
                assert data["results"] == [] and data["meta"]["total"] == 0 and data["meta"]["retrieved_at"]
    for raw, term in (("“Pīnk–Batts”", "pink batts"), ("builder’s mix", "builders mix"),
                      ("90×45", "90 x 45"), ("90x45", "90 x 45")):
        with patch.object(cli, "fetch_json", side_effect=[counts, counts, []]) as http:
            result = cli.run(["search", raw])
        assert result["meta"]["search_term"] == term
        assert [cli.parse_qs(cli.urlsplit(call.args[0]).query)["search"][0]
                for call in http.call_args_list] == [raw, term, term]
    one = dict(counts, stock_status_counts=[dict(s, count=int(s["status"] == "instock"))
                                            for s in counts["stock_status_counts"]])
    match = check(["search", "Pīnk–Batts"], [counts, one, [PINK]])
    assert match["results"][0]["sku"] == "7113170" and match["meta"]["search_term"] == "pink batts"
    check(["search", "Pīnk–Batts"], [counts, cli.nzfetch.FetchError("unavailable")], 5)
    check(["search", "Pīnk–Batts"], [counts, one, []], 6)
    # The raw spelling wins whenever it works. Keep SKU punctuation significant.
    listings = [dict(PINK, id=i) for i in range(20, 40)]
    assert check(["search", "A-B"], [FIX["counts"], listings])["meta"]["search_term"] == "A-B"
    literal = check(["sku", "ABC–123"], [[dict(PINK, sku="ABC–123")]])
    assert literal["meta"]["source_url"].endswith("sku=ABC%E2%80%93123")
    sku = check(["sku", "“ABC–123”"], [[], [dict(PINK, sku="ABC-123")]])
    assert sku["meta"]["source_url"].endswith("sku=ABC-123")
    check(["sku", "ABC–123"], [cli.nzfetch.FetchError("unavailable")], 5)
    check(["sku", "ABC123"], [[dict(PINK, sku="ABC-123")]], 2)
    numeric = dict(counts, stock_status_counts=[dict(s, count=0) for s in counts["stock_status_counts"]])
    assert check(SEARCH[:2], [numeric, products])["results"] == []
    check(SEARCH[:2], [numeric, [PINK]], 6)
    check(SEARCH[:2], [dict(counts, error="maintenance"), products], 6)
    check(SEARCH[:2], [dict(counts, taxonomy_counts=[1]), products], 6)
    check(SEARCH[:2], [counts, [PINK]], 6)
    check(SEARCH, [FIX["counts"], products], 6)
    check(SKU, [{"error": "unavailable"}], 6)
    check(SEARCH, [counts], 2)


def check_api_errors():
    from io import StringIO

    def response(url, **options):
        body = {"code": "rest_error", "message": "Service error", "data": {"status": status}}
        return json.dumps(body).encode(), "application/json", url

    for status, expected in ((429, 4), (403, 4), (503, 5), (400, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response), redirect_stdout(StringIO()) as out:
            assert cli.main([*SEARCH, "--json"]) == expected, out.getvalue()
        assert json.loads(out.getvalue())["error"]["code"] == expected


if __name__ == "__main__":
    check_api_errors()
    check_empty()
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("units, prices, stock, paging and failures")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
