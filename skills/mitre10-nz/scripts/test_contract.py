#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import importlib.util
import io
import json
import sys
import urllib.parse
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    cli_path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("mitre10_contract_cli", cli_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_national_promo_zero_not_sale() -> None:
    cli = _load_cli()
    no_promo = cli.parse_algolia_product(
        {
            "objectID": "SKU-0",
            "name": "Standard Hammer",
            "brandName": "Test",
            "prices": {"nationalRRP": 49.0, "nationalPromo": 0},
        }
    )
    assert no_promo["price"]["value"] == 49.0, f"got {no_promo['price']}"
    assert no_promo["price"]["promo"] is None, f"promo=0 leaked: {no_promo['price']}"
    assert cli.has_sale_price(no_promo) is False
    assert cli.product_price_label(no_promo) == "$49.00"

    real_promo = cli.parse_algolia_product(
        {
            "objectID": "SKU-1",
            "name": "Sale Hammer",
            "brandName": "Test",
            "prices": {"nationalRRP": 49.0, "nationalPromo": 35.0},
        }
    )
    assert real_promo["price"]["value"] == 35.0
    assert real_promo["price"]["promo"] == 35.0
    assert cli.has_sale_price(real_promo) is True
    assert "promo" in cli.product_price_label(real_promo)


def test_stores_paging_and_post_slice_count() -> None:
    cli = _load_cli()
    fake_stores = [{"staticStoreCode": str(i), "displayName": f"Store {i}"} for i in range(5)]
    fake_payload = {"stores": fake_stores, "pagination": {"totalResults": 5}}

    buf = io.StringIO()
    with mock.patch.object(cli, "request_json", return_value=fake_payload), contextlib.redirect_stdout(buf):
        cli.cmd_stores(SimpleNamespace(region=None, limit=2, page=1, json=True))
    out = json.loads(buf.getvalue())
    assert [s["code"] for s in out["stores"]] == ["2", "3"], f"page=1 ignored: {out['stores']}"
    assert out["count"] == 2, f"pre-slice count leaked: {out['count']}"


def test_algolia_limit_clamping() -> None:
    cli = _load_cli()
    hits = [
        {"objectID": f"SKU-{i}", "name": f"Item {i}", "prices": {"nationalRRP": 10.0 + i, "nationalPromo": 0}}
        for i in range(4)
    ]
    fake_resp = {"results": [{"hits": hits, "nbHits": 4, "page": 0, "nbPages": 1}]}
    with mock.patch.object(cli, "request_json", return_value=fake_resp):
        res_neg = cli.algolia_search("drill", limit=-1)
        assert res_neg["count"] == 1 and len(res_neg["products"]) == 1, f"unclamped negative limit: {res_neg}"
        res_zero = cli.algolia_search("drill", limit=0)
        assert res_zero["count"] == 1 and len(res_zero["products"]) == 1, f"unclamped zero limit: {res_zero}"


def test_cmd_product_fails_closed_on_empty_occ() -> None:
    cli = _load_cli()
    for bad in ({}, None, [], {"errors": [{"message": "not found"}]}):
        with mock.patch.object(cli, "request_json", return_value=bad):
            try:
                cli.cmd_product(SimpleNamespace(code="9999999", json=True))
            except SystemExit as exc:
                assert exc.code != 0, f"expected non-zero exit for {bad!r}"
            else:
                raise AssertionError(f"cmd_product failed open for {bad!r}")


# --- Hawk r2 #393 regression rows (offline) -------------------------------

def _run(func, args, response):
    """Run a cmd_* with request_json mocked; return (exit_code, parsed_json_or_None, urls)."""
    urls: list[str] = []

    def fake(url, **_kw):
        urls.append(url)
        return response(url) if callable(response) else response

    cli = func.__globals__
    buf = io.StringIO()
    code = 0
    with mock.patch.dict(cli, {"request_json": fake}), contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
        try:
            func(args)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
    text = buf.getvalue()
    return code, (json.loads(text) if text.strip() else None), urls


def _occ_stores_honouring_page_size(total: int = 80):
    """Fake OCC /stores that honours pageSize (and ignores any page param) like the live API."""
    all_stores = [{"staticStoreCode": str(i), "displayName": f"Store {i}"} for i in range(total)]

    def respond(url):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        size = int(q.get("pageSize", ["20"])[0])
        return {
            "stores": all_stores[:size],
            "pagination": {"currentPage": 0, "pageSize": size, "totalResults": total, "totalPages": -(-total // size)},
        }

    return respond


def _stores_args(**kw):
    base = {"region": None, "limit": 10, "page": 0, "json": True}
    base.update(kw)
    return SimpleNamespace(**base)


def test_hawk393_stores_paging_rows() -> None:
    cli = _load_cli()
    occ = _occ_stores_honouring_page_size(80)
    cases = [
        # (limit, page, expected codes)  -- rows 8, 9 and nearby valid inputs
        (10, 0, [str(i) for i in range(0, 10)]),
        (10, 1, [str(i) for i in range(10, 20)]),
        (10, 7, [str(i) for i in range(70, 80)]),
        (25, 2, [str(i) for i in range(50, 75)]),
        (30, 2, [str(i) for i in range(60, 80)]),
        (1, 5, ["5"]),
    ]
    for limit, page, expected in cases:
        rc, out, urls = _run(cli.cmd_stores, _stores_args(limit=limit, page=page), occ)
        assert rc == 0, f"limit={limit} page={page} rc={rc}"
        got = [s["code"] for s in out["stores"]]
        assert got == expected, f"limit={limit} page={page}: got {got[:3]}... count={out['count']}"
        assert out["count"] == len(expected)
        assert out["pagination"]["currentPage"] == page and out["pagination"]["pageSize"] == limit, out["pagination"]
        assert out["pagination"]["totalResults"] == 80
    # Upstream that ignores pageSize entirely (returns every store) must page the same way.
    all80 = {"stores": [{"staticStoreCode": str(i)} for i in range(80)], "pagination": {"totalResults": 80}}
    rc, out, _ = _run(cli.cmd_stores, _stores_args(limit=10, page=1), all80)
    assert rc == 0 and [s["code"] for s in out["stores"]] == [str(i) for i in range(10, 20)], out
    # Region search still uses the store-locator's own zero-based page param, unwidened.
    region_payload = {"stores": [{"staticStoreCode": "x"}], "sourceLatitude": -36.85, "sourceLongitude": 174.76}
    rc, out, urls = _run(cli.cmd_stores, _stores_args(region="auckland", limit=10, page=1), region_payload)
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(urls[0]).query)
    assert rc == 0 and q["page"] == ["1"] and q["pageSize"] == ["10"], (rc, q)


def test_hawk393_stores_schema_rows() -> None:
    cli = _load_cli()
    for bad in ([], None, {"foo": 1}):  # row 10
        rc, _out, _ = _run(cli.cmd_stores, _stores_args(), bad)
        assert rc == 6, f"stores payload {bad!r}: rc={rc}"


def test_hawk393_price_rows() -> None:
    cli = _load_cli()

    def price(prices):
        p = cli.parse_algolia_product({"objectID": "1", "name": "x", "prices": prices})
        return p["price"]["value"], p["price"]["promo"], cli.has_sale_price(p)

    assert price({"nationalRRP": 12.98, "nationalPromo": 0}) == (12.98, None, False)  # row 1
    assert price({"nationalRRP": 12.98, "nationalPromo": -1}) == (12.98, None, False)  # row 2
    assert price({"nationalRRP": 12.98})[2] is False  # row 3 absent
    assert price({"nationalRRP": 12.98, "nationalPromo": None})[2] is False  # row 3 null
    assert price({"nationalRRP": 12.98, "nationalPromo": 9.98}) == (9.98, 9.98, True)  # row 4
    v, _p, sale = price({"nationalRRP": "12.98", "nationalPromo": "9.98"})  # row 5
    assert v == 9.98 and sale is True
    assert price({"nationalRRP": 12.98, "nationalPromo": 12.98})[2] is False  # row 6
    try:  # row 7
        price({"nationalRRP": 12.98, "nationalPromo": "NaN"})
    except SystemExit as exc:
        assert exc.code == 6
    else:
        raise AssertionError("NaN promo accepted")


def test_hawk393_product_and_algolia_rows() -> None:
    cli = _load_cli()
    for bad in ({}, []):  # row 11
        rc, _o, _ = _run(cli.cmd_product, SimpleNamespace(code="123", json=True), bad)
        assert rc == 6, f"product {bad!r}: rc={rc}"
    real = {"code": "123", "name": "Claw Hammer", "price": {"value": 19.98, "formattedValue": "$19.98"}}
    rc, out, _ = _run(cli.cmd_product, SimpleNamespace(code="123", json=True), real)  # row 12
    assert rc == 0 and out["product"]["name"] == "Claw Hammer", out
    search_args = SimpleNamespace(query="drill", limit=10, page=0, json=True)
    for bad in ({"results": []}, {"results": [{}]}):  # row 13
        rc, _o, _ = _run(cli.cmd_search, search_args, bad)
        assert rc == 6, f"algolia {bad!r}: rc={rc}"
    rc, out, _ = _run(cli.cmd_search, search_args, {"results": [{"hits": []}]})  # row 14
    assert rc == 0 and out["count"] == 0, out


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    test_national_promo_zero_not_sale()
    test_stores_paging_and_post_slice_count()
    test_algolia_limit_clamping()
    test_cmd_product_fails_closed_on_empty_occ()
    test_hawk393_stores_paging_rows()
    test_hawk393_stores_schema_rows()
    test_hawk393_price_rows()
    test_hawk393_product_and_algolia_rows()
    print("[PASS] contract mitre10-nz promo, paging, limit clamp, and product fail-closed")
    raise SystemExit(0)
