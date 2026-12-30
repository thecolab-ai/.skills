#!/usr/bin/env python3
"""Verify product flags, pagination and refusal paths offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, check_fixture


def run(page, code, *args):
    output = StringIO()
    with patch.object(cli, "fetch_reply", side_effect=[page]) as fetch, redirect_stdout(output):
        assert cli.main(["PLA+", "--json", *args]) == code
    result = json.loads(output.getvalue())
    if fetch.called:
        assert result["meta"]["source_url"] == fetch.call_args.args[0]
        assert "search=PLA%2B" in result["meta"]["source_url"]
    assert result["meta"]["retrieved_at"].endswith("Z") and "latest_data" not in result["meta"]
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    products = [dict(SAMPLE, id=i+1) for i in range(11)]
    ranged = dict(products[1], type="variable", prices=dict(SAMPLE["prices"],
                  price_range={"min_amount": "2310", "max_amount": "4000"}))
    result = run([products[0], ranged], 0)
    item = result["results"][1]
    assert item["price_nzd_ex_gst"] is None and item["regular_nzd_ex_gst"] is None
    assert (item["price_min_nzd_ex_gst"], item["price_max_nzd_ex_gst"]) == ("23.10", "40.00")
    for high in ("2000", "0", "4.00", None):
        ranged["prices"]["price_range"]["max_amount"] = high
        mixed = run([products[0], ranged], 0)
        assert mixed["meta"]["skipped"] == [2] and mixed["meta"]["partial"]
        assert mixed["meta"]["total"] == 2 and len(mixed["results"]) == 1
        run([ranged], 6)
    for label in ("29.10", "<del>23.10</del>", "<del>23.10</del> <ins>19.99</ins>"):
        run([dict(SAMPLE, price_html=SAMPLE["price_html"].replace("23.10", label))], 6)
    valid = SAMPLE["price_html"].replace("23.10", "<del>25.00</del> <ins>$23.10</ins>")
    run([dict(SAMPLE, price_html=valid)], 0)
    first = run(products, 0)["meta"]
    assert first["next_page"] == 2 and first["total"] is None and first["returned"] == 10
    for broken in ({}, None, {"id": False}, {"id": 0}):
        info = run(products[:10] + [broken], 0)["meta"]
        assert info["next_page"] == 2 and info["returned"] == 10 and "position 11" in info["note"]
        info = run([broken, products[2]], 0, "--page", "2")["meta"]
        assert info["total"] == 12 and info["returned"] == 1 and info["skipped_count"] == 1
        run([products[2], broken, products[0]], 6)
        run([broken], 6)
    second = run(products[-1:], 0, "--page", "2")["meta"]
    assert "offset=10&" in second["source_url"] and second["partial"] and second["paging_complete"]
    assert second["total"] == 11 and second["next_page"] is None
    back = dict(SAMPLE, is_on_backorder=True,
                stock_availability={"class": "available-on-backorder", "text": "~2 weeks delivery"})
    assert run([back], 0)["results"][0]["availability"] == "available-on-backorder"
    sale = dict(SAMPLE, on_sale=True, prices=dict(SAMPLE["prices"], regular_price="2500"))
    assert run([sale], 0)["results"][0]["regular_nzd_ex_gst"] == "25.00"
    run([], 2, "--page", "2")
    run([], 2, "--page", "0")
    run([SAMPLE, SAMPLE], 6)
    run(products[::-1], 6)
    for change in (dict(price_html=""), dict(is_in_stock=False), dict(is_on_backorder=1),
                   dict(is_password_protected=True), dict(on_sale=True), dict(stock_availability=None)):
        run([dict(SAMPLE, **change)], 6)
    for change in (dict(currency_code="AUD"), dict(currency_minor_unit=3), dict(price=""), dict(price_range={})):
        run([dict(SAMPLE, prices=dict(SAMPLE["prices"], **change))], 6)
    run({}, 6)
    run(cli.nzfetch.FetchError("timeout"), 5)
    run(cli.nzfetch.Blocked("blocked"), 4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(limited, 4)["error"]["retry_after"] == "60"


def check_search():
    def search(query, products, *args):
        with patch.object(cli, "fetch_reply", return_value=products):
            return cli.lookup([query, *args])

    sample = dict(SAMPLE, name="Esun PETg CF &#8211; Carbon Fiber", sku="76664-1")
    other = dict(SAMPLE, id=102, name="Carbon cleaning brush")
    result = search("“PĒTG” CF—Carbon Fiber", [sample, other])
    assert "search=carbon&" in result["meta"]["source_url"]
    assert result["meta"]["query"] == "“PĒTG” CF—Carbon Fiber"
    assert "search=petg&" in search("“PĒTG”", [sample])["meta"]["source_url"]
    assert [r["sku"] for r in result["results"]] == ["76664-1"]
    assert result["meta"]["total"] == 1
    assert "search=76664-1&" in search("76664–1", [sample])["meta"]["source_url"]
    empty = search("carbon red", [sample, other])
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    assert search("carbon red", [sample, {}])["error"]["code"] == 6
    assert search("carbon", [SAMPLE])["error"]["code"] == 6
    assert search("carbon", [sample, dict(SAMPLE, id=102)])["meta"]["skipped"] == [102]
    assert search("carbon", [sample, dict(other, sku="�")])["meta"]["skipped"] == [102]
    products = [dict(sample, id=i+1) for i in range(11)] + [other]
    assert search("carbon PETG", products)["meta"]["next_page"] == 2
    second = search("carbon PETG", products, "--page", "2")
    assert second["meta"]["total"] == 11 and second["results"][0]["id"] == 11
    assert search("carbon PETG", products, "--page", "3")["error"]["code"] == 2
    assert search("carbon PETG", [dict(sample, id=i+1) for i in range(100)])["error"]["code"] == 6
    result = search("carbon PETG", [sample, other, {}])
    assert result["meta"]["skipped"] == ["position 3 (unknown ID)"]


def check_sku_phrases():
    black = dict(SAMPLE, name="PETg 1Kg BLACK", sku="76664-1")
    gray = dict(SAMPLE, id=102, name="PETg 1Kg GRAY", sku="76664-6665")
    for query, expected in (("76664-1 PETG", ["76664-1"]), ("PETG 76664–1", ["76664-1"]),
                            ("76664-1 GRAY", [])):
        with patch.object(cli, "fetch_reply", return_value=[black, gray]):
            data = cli.lookup([query])
        assert [row["sku"] for row in data["results"]] == expected, query
        assert data["meta"]["total"] == len(expected) and not data["meta"]["partial"]


def check_full_batch():
    broad = [dict(SAMPLE, id=i+1, name="3D printer") for i in range(100)]
    exact = dict(SAMPLE, id=104, name="Creatbot D600 PRO 3 HS")
    for page, hits in ((1, [exact]), (2, [exact]), (1, [])):
        with patch.object(cli, "fetch_reply", side_effect=[broad, hits]) as fetch:
            data = cli.lookup(["3 H", "--page", str(page)])
        assert fetch.call_count == 2
        meta = data["meta"]
        assert [row["id"] for row in data["results"]] == [row["id"] for row in hits]
        assert "search=3+H&" in meta["source_url"] and f"offset={(page-1)*10}&" in meta["source_url"]
        assert meta["partial"] and "literal phrase" in meta["note"]


def check_options():
    attr = dict(name="Size &amp; diameter", has_variations=True, terms=[{"name": "0.4mm"}, {"name": "0.6mm"}])
    variable = dict(SAMPLE, type="variable", attributes=[attr, dict(attr, has_variations=False)])
    row, = run([variable], 0)["results"]
    assert row["option_labels"] == [{"name": "Size & diameter", "values": ["0.4mm", "0.6mm"]}]
    assert run([dict(variable, type="simple")], 0)["results"][0]["option_labels"] == []
    assert run([variable, dict(variable, id=102, attributes=[dict(attr, terms=[])])], 0)["meta"]["skipped"] == [102]
    for bad in ([dict(attr, has_variations="true")], {}, ""):
        assert run([variable, dict(variable, id=102, attributes=bad)], 0)["meta"]["skipped"] == [102]
    out = StringIO()
    with patch.object(cli, "fetch_reply", return_value=[variable]), redirect_stdout(out):
        assert cli.main(["PLA+"]) == 0
    assert "Size & diameter • 0.4mm, 0.6mm" in out.getvalue()


def check_empty():
    empty = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    for flags in (["--json"], []):
        out = StringIO()
        with patch.object(cli, "fetch_reply", return_value=empty), redirect_stdout(out):
            assert cli.main(["zzqxv94726", *flags]) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No products listed" in out.getvalue()


def check_redirects():
    body = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_bytes()
    args = ["PLA+ filament"]

    def redirected(url, **kwargs):
        path, query = url.split("?")
        pairs = reversed(query.replace("+", "%20").split("&"))
        return body, "application/json", path + "/?" + "&".join(pairs)

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=redirected) as fetch:
        reply = cli.lookup(args)
        assert "error" not in reply and reply["results"] == []
        url = fetch.call_args.args[0]
    for final in (url.split("?")[0], url.replace("search=", "other="),
                  url.replace("offset=0", ""), url + "&search=other"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", final)):
            error = cli.lookup(args)["error"]
            assert error["code"] == 6 and "Redirect" in error["message"]

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (body, "text/html", url)):
        assert cli.lookup(args)["error"]["code"] == 6


if __name__ == "__main__":
    check_full_batch()
    check_sku_phrases()
    check_search()
    check_options()
    check_redirects()
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["product flags", "pagination", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
