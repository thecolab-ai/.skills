#!/usr/bin/env python3
"""Deterministic repository contract test and store-finder fixture checks for this skill."""
import contextlib
import email.message
import importlib.util
import io
import json
import os
import sys
import types
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

os.environ.pop("FETCH_PROXY", None)

spec = importlib.util.spec_from_file_location("the_warehouse_nz_cli_contract", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def fixture_checks() -> None:
    # No region must not fall back to caller geo-IP (a non-NZ host got zero stores).
    national = cli.stores_params(None)
    assert "region" not in national and national["radius"] >= 1600
    assert -48 < national["lat"] < -34 and 166 < national["long"] < 179
    assert cli.stores_params("NZ-AUK") == {"region": "NZ-AUK"}
    url = cli.url_with_params(cli.STORES_PATH, national)
    assert "lat=-41.0" in url and "long=174.0" in url and "radius=2000" in url
    print("[PASS] stores without region send an explicit NZ-wide search circle")

    payload = json.loads((SKILL / "tests" / "fixtures" / "stores-findstores.json").read_text(encoding="utf-8"))
    stores = cli.parse_stores_payload(payload)
    assert [store["id"] for store in stores] == ["9001", "9002"]
    assert stores[0]["region"] == "Auckland" and stores[0]["hours_today"] == "8am - 9pm"
    assert stores[1]["address"] == "2 Fixture Street, Dunedin"
    print("[PASS] fixture Stores-FindStores payload parses")

    for malformed in ({}, {"stores": []}, {"stores": {"searchKey": {}}}):
        try:
            cli.parse_stores_payload(malformed)
        except SystemExit:
            continue
        raise AssertionError(f"malformed store payload accepted: {malformed!r}")
    print("[PASS] malformed store payloads fail closed")


class FakeResponse(io.BytesIO):
    def __init__(self, body: bytes, url: str, content_type: str) -> None:
        super().__init__(body)
        self._url = url
        self.headers = email.message.Message()
        self.headers["Content-Type"] = content_type
        self.status = 200

    def geturl(self) -> str:
        return self._url


def run_cli(argv: list[str], *, body: str = "", status: int = 200, content_type: str = "text/html; charset=utf-8"):
    """Run main() through request() -> nzfetch -> urllib with only the socket layer faked."""

    def fake_open(self, req, data=None, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if status != 200:
            headers = email.message.Message()
            headers["Content-Type"] = content_type
            raise urllib.error.HTTPError(url, status, "fixture", headers, io.BytesIO(body.encode()))
        return FakeResponse(body.encode("utf-8"), url, content_type)

    out, err = io.StringIO(), io.StringIO()
    original = urllib.request.OpenerDirector.open
    urllib.request.OpenerDirector.open = fake_open
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = cli.main(argv)
            except SystemExit as exc:
                rc = exc.code if isinstance(exc.code, int) else 1
    finally:
        urllib.request.OpenerDirector.open = original
    assert "Traceback" not in err.getvalue(), err.getvalue()
    return rc, out.getvalue(), err.getvalue()


def search_products(markup: str) -> list[dict]:
    rc, out, err = run_cli(["search", "fixture", "--limit", "5", "--json"], body=markup)
    assert rc == 0, (rc, out, err)
    return json.loads(out)["products"]


def tile(pid: str, inner: str, gtm: str = "") -> str:
    gtm_attr = f" data-gtm-product='{gtm}'" if gtm else ""
    return f'<div class="product-tile" data-pid="{pid}"{gtm_attr}>{inner}</div>'


def link(name: str, pid: str) -> str:
    return f'<a class="link" href="/p/{pid.lower()}">{name}</a>'


def price_checks() -> None:
    # Failing inputs from review: price div children must not have their digits joined.
    rows = [
        ("sales + promo", '<div class="price" data-test-id="price"><div class="sales">$24.50</div><div class="promo">Save $5</div></div>', 24.5),
        ("sales + strike-through was", '<div class="price" data-test-id="price"><div class="sales">$24.50</div><div class="strike-through">$29.99</div></div>', 24.5),
        # Own nearby rows.
        ("was before sales (SFCC order)", '<div class="price" data-test-id="price"><span class="strike-through list"><span class="value">$29.99</span></span> <span class="sales"><span class="value">$24.50</span></span></div>', 24.5),
        ("unclassed value + promo text", '<div class="price" data-test-id="price"><div>NZ</div><div>$1,299.00</div><div>Save $200</div></div>', 1299.0),
        ("plain single price", '<div class="price" data-test-id="price">$7.00</div>', 7.0),
        ("only a was price", '<div class="price" data-test-id="price"><span class="strike-through">$29.99</span></div>', 29.99),
        # Review regression: a grouping (non-breaking) space must not truncate $1 299.00 to $1.00.
        ("sales with &nbsp; thousands group", '<div class="price" data-test-id="price"><span class="sales">$1&nbsp;299.00</span></div>', 1299.0),
        ("sales with narrow-space thousands group", '<div class="price" data-test-id="price"><span class="sales">$1\u202f299.00</span></div>', 1299.0),
        ("nested sale From + Save sibling", '<div class="price" data-test-id="price"><div class="sales"><span>From $1,049.00</span></div><div class="promo">Save $100</div></div>', 1049.0),
        ("sale NZD + multibuy sibling", '<div class="price" data-test-id="price"><div class="sales">NZD $24.50</div><div class="promo">2 for $40</div></div>', 24.5),
    ]
    failures = []
    for label, price_html, want in rows:
        products = search_products(tile("R1", link("Thing", "R1") + price_html))
        got = products[0]["price"] if len(products) == 1 else products
        if got != want:
            failures.append(f"{label}: want {want!r}, got {got!r}")
    assert not failures, "tile price rows failed:\n  " + "\n  ".join(failures)
    print(f"[PASS] tile price takes the first/current money token ({len(rows)} rows)")

    # as_float must never concatenate separate amounts.
    assert cli.as_float("$24.50 Save $5") == 24.5
    assert cli.as_float("$1,299.00") == 1299.0
    assert cli.as_float("19.99") == 19.99 and cli.as_float(5) == 5.0
    assert cli.as_float("na") is None and cli.as_float("Save") is None
    print("[PASS] as_float parses the first money token only")


def regression_probe_checks() -> None:
    realistic = tile(
        "R1",
        '<div class="image-container"><a href="/p/kids-bike-r1"><img class="tile-image" src="/i.jpg" alt="Kids Bike"></a></div>'
        '<div class="pdp-link"><a class="link" href="/p/kids-bike-r1"><b>Kids Bike</b> 16in</a></div>'
        '<div class="price" data-test-id="price"><div class="sales"><span class="value">$99.00</span></div></div>'
        '<div class="availability-stock-status" data-stock-status="IN_STOCK" data-orderable="true"></div>',
    )
    got = search_products(realistic)
    assert [(p["sku"], p["name"], p["price"]) for p in got] == [("R1", "Kids Bike 16in", 99.0)], got

    before = tile("R2", '<div class="tile-body"><div class="price" data-test-id="price"><div><span>$12.00</span></div></div></div>' + link("Mug", "R2"))
    assert [(p["name"], p["price"]) for p in search_products(before)] == [("Mug", 12.0)]

    after = tile("R3", link("Towel", "R3") + '<div class="tile-footer"><div class="price" data-test-id="price"><span>$7.50</span></div></div>')
    assert [(p["name"], p["price"]) for p in search_products(after)] == [("Towel", 7.5)]

    two = (
        tile("A1", '<div><div><div>' + link("A", "A1") + '</div></div></div><div class="price" data-test-id="price"><div><div>$1.00</div></div></div>')
        + tile("B1", link("B", "B1") + '<div class="price" data-test-id="price">$2.00</div>')
    )
    assert [(p["name"], p["price"]) for p in search_products(two)] == [("A", 1.0), ("B", 2.0)]

    gtm = tile(
        "R4",
        link("Kettle", "R4") + '<div class="price" data-test-id="price"><div class="sales">$49.00</div><div class="strike-through">$59.00</div></div>',
        gtm='{"id":"R4","name":"Kettle","price":"49.00"}',
    )
    assert [p["price"] for p in search_products(gtm)] == [49.0]

    amp = tile("R5", link("Toy &amp; Co", "R5") + '<div class="price" data-test-id="price">$9.99</div>')
    assert [(p["name"], p["price"]) for p in search_products(amp)] == [("Toy & Co", 9.99)]

    # The live site's empty page (checked 2026-12-22) carries a backwards count.
    for count in ("1 &ndash; 0 of 0 products", "10,467 &ndash; 10,466 of 10,466 products"):
        rc, out, _ = run_cli(["search", "fixture", "--json"], body=f'<div class="header-bar"><p class="mb-0">{count}</p></div>')
        assert rc == 0 and json.loads(out)["count"] == 0, out
    print("[PASS] review regression probe tiles parse unchanged")

    rc, _, _ = run_cli(["search", "fixture", "--json"], status=403, body="Forbidden")
    assert rc == 4, rc
    rc, _, _ = run_cli(["search", "fixture", "--json"], status=500, body="oops")
    assert rc == 5, rc
    rc, _, _ = run_cli(["stores", "--json"], body="<html><body>Down for maintenance</body></html>")
    assert rc == 6, rc
    challenge = "<html><title>Just a moment...</title><body>Checking your browser</body></html>"
    for argv in (["search", "toys", "--json"], ["product", "R123", "--json"], ["stores", "--json"]):
        rc, out, _ = run_cli(argv, body=challenge)
        assert rc == 4 and json.loads(out)["error"] == "blocked", (argv, rc, out)
    rc, out, _ = run_cli(["search", "toys", "--json"], body="<html><title>Access Denied</title></html>")
    assert rc == 4, (rc, out)
    print("[PASS] hostile upstream probes fail closed (403/500/maintenance/challenge)")


def no_proxy_retry_checks() -> None:
    """A block must never be retried through nzfetch's env rotating proxy."""
    calls: list[object] = []

    def fake_open(self, req, data=None, timeout=None):
        calls.append(self)
        headers = email.message.Message()
        headers["Content-Type"] = "text/html"
        raise urllib.error.HTTPError(req.full_url, 403, "fixture", headers, io.BytesIO(b"Forbidden"))

    saved = {k: os.environ.get(k) for k in ("FETCH_PROXY", "HTTPS_PROXY", "https_proxy", "PROXY_RETRIES")}
    os.environ.update({
        "FETCH_PROXY": "http://user:secret@proxy.invalid:8080",
        "HTTPS_PROXY": "http://user:secret@proxy.invalid:8080",
        "PROXY_RETRIES": "3",
    })
    original = urllib.request.OpenerDirector.open
    urllib.request.OpenerDirector.open = fake_open
    try:
        assert cli.nzfetch.proxy_url() == "", "nzfetch proxy lookup must be pinned to direct"
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = cli.main(["search", "toys", "--json"])
            except SystemExit as exc:
                rc = exc.code
    finally:
        urllib.request.OpenerDirector.open = original
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    assert rc == 4, (rc, out.getvalue(), err.getvalue())
    assert len(calls) == 1, f"expected one direct attempt, got {len(calls)}"
    assert "secret" not in out.getvalue() + err.getvalue()
    print("[PASS] blocked request is not retried through a rotating proxy")


def non_finite_number_checks() -> None:
    """Upstream 1e309/NaN/Infinity must exit 6 (schema), never a traceback or invalid JSON."""

    def stores(lat: str, lon: str = "174.0", extra: str = "") -> str:
        return '{"stores":{"stores":[{"ID":"1","name":"Fixture","latitude":%s,"longitude":%s%s}]}}' % (lat, lon, extra)

    json_ct = "application/json"
    rows = [
        (["stores", "--json"], stores("1e309"), 6),
        (["stores", "--json"], stores("-36.8", "-1e309"), 6),
        (["stores", "--json"], stores("NaN"), 6),
        (["stores", "--json"], stores("Infinity"), 6),
        (["stores", "--json"], stores("-36.8", "174.0", ',"isOpenNow":1e999'), 6),
        (["stores", "--json"], stores("-36.85"), 0),
        (["stores", "--json"], stores("null", "null"), 0),
        (["stores", "--json"], stores('"1e309"'), 0),
        (["stores"], stores("1e309"), 0),
    ]
    for argv, body, want in rows:
        rc, out, err = run_cli(argv, body=body, content_type=json_ct)
        assert rc == want, (argv, body, rc, out, err)
        if want == 6:
            assert out == "" and "schema error" in err, (body, out, err)
        elif "--json" in argv:
            json.loads(out, parse_constant=lambda c: (_ for _ in ()).throw(AssertionError(c)))
    # Same guard covers product listings: a non-finite GTM barcode.
    markup = tile("N1", link("Widget", "N1") + '<div class="price" data-test-id="price">$5.00</div>',
                  gtm='{"id":"N1","name":"Widget","price":"5.00","productEAN":1e309}')
    rc, out, err = run_cli(["search", "widget", "--json"], body=markup)
    assert rc == 6 and out == "" and "schema error" in err, (rc, out, err)
    print("[PASS] non-finite upstream numbers exit 6 with no traceback or invalid JSON")


def honest_answer_checks() -> None:
    """Regressions: unrelated filler, unknown regions/SKUs and changed pages must not look like clean answers."""
    # Trimmed from a live "royal canin" search on 2026-12-22: the site has none and returns other brands.
    grid = "<div>1 &ndash; 2 of 190 products</div>" + "".join(
        tile(pid, link(name, pid) + '<div class="price" data-test-id="price">$11.99</div>',
             gtm=json.dumps({"id": pid, "name": name, "brand": brand, "price": "11.99", "productEAN": ean}))
        for pid, name, brand, ean in (
            ("R1", "Friskies 7 Favorites Dry Cat Food 1.4kg", "Friskies", "9300605155893"),
            ("R2", "TUX NZ Tasty Bites Chicken Dry Dog Food 15kg", "Tux", "9400556018558"),
        )
    )
    rc, out, _ = run_cli(["search", "royal canin", "--json"], body=grid)
    data = json.loads(out)
    assert rc == 0 and data["query_matches"] == 0 and len(data["warnings"]) == 1, data
    assert [p["matches_query"] for p in data["products"]] == [False, False]
    assert data["source_url"].startswith("https://www.thewarehouse.co.nz/search/") and data["retrieved_at"].endswith("Z")
    rc, out, _ = run_cli(["search", "royal canin"], body=grid)
    assert rc == 0 and "Note: 2 of 2 products do not contain every word of 'royal canin'" in out, out
    rc, out, _ = run_cli(["search", "dog foods", "--limit", "1", "--json"], body=grid)
    assert json.loads(out)["query_matches"] == 0  # first tile is cat food
    rc, out, _ = run_cli(["search", "friskies favorite", "--limit", "1", "--json"], body=grid)
    data = json.loads(out)
    assert data["query_matches"] == 1 and data["warnings"] == [], data
    rc, out, _ = run_cli(["search", "friskies", "--limit", "500", "--json"], body=grid)
    assert any("--limit 500 was reduced to 96" in w for w in json.loads(out)["warnings"]), out
    print("[PASS] search says when products do not match the words searched for")

    empty = '{"stores":{"stores":[]}}'
    for region in ("narnia", "NZ-XXX", ""):
        rc, out, err = run_cli(["stores", "--region", region, "--json"], body=empty, content_type="application/json")
        assert rc == 2 and out == "" and "unknown region" in err and "NZ-AUK" in err, (region, rc, out, err)
    rc, _, _ = run_cli(["stores", "--region", "Hawke's Bay", "--json"], body=empty, content_type="application/json")
    assert rc == 0
    rc, out, err = run_cli(["stores", "--json"], body=empty, content_type="application/json")
    assert rc == 6 and out == "" and "no stores at all" in err, (rc, out, err)
    print("[PASS] unknown region and an empty national list are errors, not zero stores")

    rc, out, err = run_cli(["product", "R9999999", "--json"], status=404, body="gone")
    data = json.loads(out)
    assert rc == 2 and data["error"] == "not_found" and data["products"] == [] and data["count"] == 0, (rc, out)
    rc, out, err = run_cli(["product", "R1", "--json"], body="<html><title>Widget</title><body>new layout</body></html>")
    assert rc == 6 and out == "" and "schema error" in err, (rc, out, err)
    print("[PASS] unknown SKU and changed product page are errors, not zero products")


def empty_reply_checks() -> None:
    """Only a real HTTP 404 means "no such product"; an empty successful reply is a changed or broken source."""
    blanks = ("", "  \n\t ", "\ufeff", "&nbsp;", "<html></html>")
    for body in blanks:
        for argv in (["product", "R9999999"], ["search", "toys"], ["specials"], ["specials", "toys"], ["stores"], ["stores", "--region", "Otago"]):
            for flags in ([], ["--json"]):
                for content_type in ("text/html; charset=utf-8", "application/json", ""):
                    rc, out, err = run_cli([*argv, *flags], body=body, content_type=content_type)
                    assert rc == 6 and '"count"' not in out and "404" not in err and "block" not in out + err, (argv, body, content_type, rc, out, err)
    # A count that promises products, with none readable, is a changed page.
    rc, out, _ = run_cli(["search", "toys", "--json"], body="<p>1 &ndash; 32 of 73 products</p><div class='new-tile'></div>")
    assert rc == 6 and out == "", (rc, out)
    # A 404 stays "not found" whatever its body, and other errors never become one.
    for body in ("", " ", "gone"):
        rc, out, _ = run_cli(["product", "R9999999", "--json"], status=404, body=body)
        assert rc == 2 and json.loads(out)["error"] == "not_found", (rc, out)
    for status in (400, 410, 500, 503):
        rc, out, _ = run_cli(["product", "HTTP 404", "--json"], status=status)
        assert rc == 5 and out == "", (status, rc, out)
    rc, out, _ = run_cli(["search", "toys", "--json"], status=404)
    assert rc == 5 and out == "", (rc, out)

    # The browser path must tell the same states apart.
    def browser(status: int, text: str):
        page = types.SimpleNamespace(goto=lambda *a, **k: None, evaluate=lambda _js, arg: {"status": status, "url": arg["url"], "text": text})
        return types.SimpleNamespace(launch=lambda **k: types.SimpleNamespace(new_page=lambda: page, close=lambda: None))

    for status, text, want in ((404, "", 2), (404, "gone", 2), (200, "", 6), (200, " \n", 6), (204, "", 6), (0, "", 6), (404, "Just a moment...", 4)):
        with patch.dict(sys.modules, {"cloakbrowser": browser(status, text)}):
            rc, out, err = run_cli(["product", "R9999999", "--json", "--browser"], status=403)
        assert rc == want and ("not_found" in out) == (want == 2), (status, text, rc, out, err)
    print("[PASS] an empty successful reply is never reported as HTTP 404 or zero results")

    ld = '<script type="application/ld+json">{"@type":"Product","sku":"R1","name":"Widget","offers":{"price":"5"%s}}</script>'
    for extra, want in ((',"availability":"http://schema.org/InStock"', True), (',"availability":"http://schema.org/OutOfStock"', False),
                        (',"availability":"http://schema.org/PreOrder"', None), ("", None)):
        rc, out, _ = run_cli(["product", "R1", "--json"], body=ld % extra)
        assert rc == 0 and json.loads(out)["products"][0]["in_stock"] is want, (extra, out)
    print("[PASS] unstated stock is unknown, not out of stock")


if __name__ == "__main__":
    honest_answer_checks()
    empty_reply_checks()
    fixture_checks()
    price_checks()
    regression_probe_checks()
    no_proxy_retry_checks()
    non_finite_number_checks()
    raise SystemExit(run_contract_test(SKILL))
