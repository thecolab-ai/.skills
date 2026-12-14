#!/usr/bin/env python3
"""Deterministic repository contract and regression tests for dimples-nz."""
from __future__ import annotations

import contextlib
import http.client
import importlib.util
import io
import json
import stat
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES = SKILL_DIR / "tests" / "fixtures"
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

_spec = importlib.util.spec_from_file_location("dimples_nz_cli", SKILL_DIR / "scripts" / "cli.py")
assert _spec and _spec.loader
cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli)


class _FakeResponse:
    def __init__(self, body: bytes | None = None, *, url: str, read_error: Exception | None = None) -> None:
        self._body = body or b""
        self._url = url
        self._read_error = read_error

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def geturl(self) -> str:
        return self._url

    def read(self, size: int = -1) -> bytes:
        if self._read_error is not None:
            raise self._read_error
        return self._body


class _FakeOpener:
    def __init__(self, response: _FakeResponse) -> None:
        self._response = response

    def open(self, request: object, timeout: int) -> _FakeResponse:
        return self._response


def _run_cli(argv: list[str], response: _FakeResponse) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    with (
        patch.object(cli.urllib.request, "build_opener", return_value=_FakeOpener(response)),
        contextlib.redirect_stdout(stdout),
        contextlib.redirect_stderr(stderr),
    ):
        code = cli.main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class DimplesRegressionTests(unittest.TestCase):
    def test_fetch_http_exception_on_read_exits_5(self) -> None:
        url = "https://www.dimples.co.nz/products/test-item.js"
        for exc in (
            http.client.IncompleteRead(b"partial", 64),
            http.client.RemoteDisconnected("Remote end closed connection without response"),
        ):
            code, out, err = _run_cli(["product", "test-item", "--json"], _FakeResponse(url=url, read_error=exc))
            self.assertEqual(code, 5, f"expected transport exit 5 for {type(exc).__name__}, got {code}")
            self.assertEqual(out, "")
            self.assertIn("network error", err.lower())
            self.assertNotIn("Traceback", err)

    def test_fetch_oserror_on_read_exits_5(self) -> None:
        url = "https://www.dimples.co.nz/products/test-item.js"
        for exc in (ConnectionResetError("Connection reset by peer"), OSError("socket error")):
            code, out, err = _run_cli(["product", "test-item", "--json"], _FakeResponse(url=url, read_error=exc))
            self.assertEqual(code, 5, f"expected transport exit 5 for {type(exc).__name__}, got {code}")
            self.assertEqual(out, "")
            self.assertIn("network error", err.lower())
            self.assertNotIn("Traceback", err)

    def test_invalid_and_nonfinite_json_exits_6(self) -> None:
        url = "https://www.dimples.co.nz/products/test-item.js"
        for payload in (
            b"{not json",
            b'{"id": 1, "handle": "test-item", "title": "T", "price": NaN, "variants": [{"id": 2, "price": 100}]}',
            b'{"id": 1, "handle": "test-item", "title": "T", "price": Infinity, "variants": [{"id": 2, "price": 100}]}',
            b'{"id": 1, "handle": "test-item", "title": "T", "price": -Infinity, "variants": [{"id": 2, "price": 100}]}',
            b'{"id": 1, "handle": "test-item", "title": "T", "price": 1e309, "variants": [{"id": 2, "price": 100}]}',
        ):
            code, out, err = _run_cli(["product", "test-item", "--json"], _FakeResponse(payload, url=url))
            self.assertEqual(code, 6, f"expected schema exit 6 for {payload!r}, got {code}")
            self.assertEqual(out, "")
            self.assertIn("invalid json", err.lower())

    def test_emit_rejects_nan_with_allow_nan_false(self) -> None:
        with self.assertRaises(cli.StorefrontError) as ctx:
            cli.emit({"price": float("nan")}, True)
        self.assertEqual(ctx.exception.exit_code, 6)

    def test_product_normalizes_zero_compare_at_price_and_preserves_nonzero(self) -> None:
        for zero_val in (0, "0", "0.00", 0.0):
            raw = {
                "id": 101,
                "handle": "merino-sheet",
                "title": "Merino Sheet",
                "price": 3795,
                "compare_at_price": zero_val,
                "available": True,
                "variants": [
                    {
                        "id": 201,
                        "title": "Default",
                        "sku": "MS1",
                        "price": 3795,
                        "compare_at_price": zero_val,
                        "available": True,
                    }
                ],
            }
            detail = cli.normalize_detail(raw)
            self.assertIsNone(detail["compare_at_price"], f"product compare_at_price {zero_val!r} must be None")
            self.assertIsNone(
                detail["variants"][0]["compare_at_price"],
                f"variant compare_at_price {zero_val!r} must be None",
            )

        # Neighboring valid non-zero compare_at_price and normal product JSON must stay intact.
        valid_raw = {
            "id": 102,
            "handle": "cot-bundle",
            "title": "Cot Bundle",
            "price": 119900,
            "compare_at_price": 132800,
            "available": True,
            "variants": [
                {
                    "id": 202,
                    "title": "Natural",
                    "sku": "CB1",
                    "price": 119900,
                    "compare_at_price": "132800",
                    "available": True,
                }
            ],
        }
        url = "https://www.dimples.co.nz/products/cot-bundle.js"
        code, out, err = _run_cli(
            ["product", "cot-bundle", "--json"],
            _FakeResponse(json.dumps(valid_raw).encode("utf-8"), url=url),
        )
        self.assertEqual(code, 0, err)
        parsed = json.loads(out)
        self.assertEqual(parsed["product"]["price"], 1199.0)
        self.assertEqual(parsed["product"]["compare_at_price"], 1328.0)
        self.assertEqual(parsed["product"]["variants"][0]["compare_at_price"], 1328.0)

    def test_stores_parses_store_locations_with_spaced_attrs_and_entities(self) -> None:
        html_bytes = (FIXTURES / "store-locator.html").read_bytes()
        url = "https://www.dimples.co.nz/pages/store-locator"
        code, out, err = _run_cli(["stores", "--json"], _FakeResponse(html_bytes, url=url))
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["title"], "Dimples Store Finder – Auckland & Christchurch")
        self.assertEqual(data["description"], "Find Dimples stores in Auckland & Christchurch")
        self.assertEqual(data["count"], 2)
        stores = data["stores"]
        self.assertEqual([s["name"] for s in stores], ["Auckland", "Christchurch"])
        self.assertEqual(stores[0]["address"], "25 Kent Street, Newmarket, Auckland")
        self.assertEqual(stores[0]["phone"], "+64 9 523 4161")
        self.assertEqual(stores[0]["url"], "https://www.dimples.co.nz/pages/auckland-store")
        self.assertIn("Monday to Saturday: 10:00 AM to 5:00 PM", stores[0]["hours"])
        self.assertEqual(stores[1]["address"], "20 Durham Street South, Sydenham, Christchurch")
        self.assertEqual(stores[1]["phone"], "+64 3 662 9898")
        self.assertEqual(stores[1]["url"], "https://www.dimples.co.nz/pages/christchurch-store")
        self.assertIn("Saturday & Sunday: 10:00 AM to 5:00 PM", stores[1]["hours"])

    def test_stores_fails_closed_on_empty_or_error_html(self) -> None:
        url = "https://www.dimples.co.nz/pages/store-locator"
        for html in (
            b"",
            b"<html><body></body></html>",
            b"<html><head><title>503 Maintenance</title></head><body><h1>Back soon</h1></body></html>",
        ):
            code, out, err = _run_cli(["stores", "--json"], _FakeResponse(html, url=url))
            self.assertEqual(code, 6, f"expected schema exit 6 for {html!r}, got {code}")
            self.assertEqual(out, "")
            self.assertTrue(err.strip())

    # --- Hawk r2 #432: store parsing must be scoped per store container -------

    STORE_URL = "https://www.dimples.co.nz/pages/store-locator"

    @staticmethod
    def _three_store_page(close_p: bool = True) -> bytes:
        end_p = "</p>" if close_p else ""
        stores = [
            ("Mount Wellington &amp; Sylvia Park", "286 Mount Wellington Hwy", "Opening Hours: Mon&ndash;Fri 9am&#8211;5pm",
             "tel:+64 9 555 0101", "09 555 0101", "https://www.dimples.co.nz/pages/mt-wellington"),
            ("Hamilton", "10 Te Rapa Road", "Opening Hours: Daily 10am &ndash; 4pm",
             "tel:+64 7 555 0202", "07 555 0202", "/pages/hamilton"),
            ("Tauranga", "5 Cameron Road", "Opening Hours: Sat 9am &amp; Sun 10am",
             "tel:+64 7 555 0303", "07 555 0303", "https://evil.example/pages/tauranga"),
        ]
        blocks = []
        for name, addr, hours, tel, phone, href in stores:
            blocks.append(
                f'<div class="  shopify-block   store-location  card ">'
                f'<h3 class="store-location__title  h3">{name}</h3>'
                f'<div class="store-location__text rte">'
                f'<p>{addr}{end_p}<p>{hours}{end_p}'
                f'<p><a href="{tel}">{phone}</a> <a href="{href}">Visit</a>{end_p}'
                f'</div></div>'
            )
        return ("<html><head><title>Stores</title></head><body><div class=\"store-locator\">"
                + "".join(blocks) + "</div></body></html>").encode("utf-8")

    def _stores(self, html: bytes) -> tuple[int, dict | None, str]:
        code, out, err = _run_cli(["stores", "--json"], _FakeResponse(html, url=self.STORE_URL))
        self.assertNotIn("Traceback", err)
        return code, (json.loads(out) if code == 0 else None), err

    def _assert_three_stores(self, data: dict) -> None:
        self.assertEqual(data["count"], 3)
        stores = data["stores"]
        self.assertEqual([s["name"] for s in stores], ["Mount Wellington & Sylvia Park", "Hamilton", "Tauranga"])
        self.assertEqual([s["address"] for s in stores], ["286 Mount Wellington Hwy", "10 Te Rapa Road", "5 Cameron Road"])
        self.assertEqual(stores[0]["hours"], ["Mon–Fri 9am–5pm"])
        self.assertEqual(stores[1]["hours"], ["Daily 10am – 4pm"])
        self.assertEqual(stores[2]["hours"], ["Sat 9am & Sun 10am"])
        self.assertEqual([s["phone"] for s in stores], ["09 555 0101", "07 555 0202", "07 555 0303"])
        self.assertEqual(stores[0]["url"], "https://www.dimples.co.nz/pages/mt-wellington")
        self.assertEqual(stores[1]["url"], "https://www.dimples.co.nz/pages/hamilton")
        self.assertIsNone(stores[2]["url"], "off-site store link must be dropped")

    def test_stores_three_closed_blocks_with_entities_and_offsite_link(self) -> None:
        code, data, err = self._stores(self._three_store_page(close_p=True))
        self.assertEqual(code, 0, err)
        self._assert_three_stores(data)

    def test_stores_unclosed_p_does_not_merge_stores(self) -> None:
        code, data, err = self._stores(self._three_store_page(close_p=False))
        self.assertEqual(code, 0, err)
        self._assert_three_stores(data)

    def test_stores_unclosed_li_layout_does_not_merge_stores(self) -> None:
        html = (
            "<html><body><ul class=store-list>"
            "<li class=store-location><h3 class=store-location__title>Mount Wellington &amp; Sylvia Park</h3>"
            "<div class=store-location__text><p>286 Mount Wellington Hwy<p>Opening Hours: Mon&ndash;Fri 9am&#8211;5pm</div>"
            "<li class=store-location><h3 class=store-location__title>Hamilton</h3>"
            "<div class=store-location__text><p>10 Te Rapa Road<p>Opening Hours: Daily 10am &ndash; 4pm</div>"
            "<li class=store-location><h3 class=store-location__title>Tauranga</h3>"
            "<div class=store-location__text><p>5 Cameron Road<p>Opening Hours: Sat 9am &amp; Sun 10am</div>"
            "</ul></body></html>"
        ).encode("utf-8")
        code, data, err = self._stores(html)
        self.assertEqual(code, 0, err)
        self.assertEqual([s["name"] for s in data["stores"]], ["Mount Wellington & Sylvia Park", "Hamilton", "Tauranga"])
        self.assertEqual([s["address"] for s in data["stores"]], ["286 Mount Wellington Hwy", "10 Te Rapa Road", "5 Cameron Road"])
        self.assertEqual(data["stores"][2]["hours"], ["Sat 9am & Sun 10am"])

    def test_stores_unclosed_span_stays_in_its_store(self) -> None:
        html = (
            b"<div class=store-location><h2 class=store-location__title><span>A</h2>"
            b"<div class=store-location__text><p><span>1 A Street</p><p>Store Hours: 9-5</p></div></div>"
            b"<div class=store-location><h2 class=store-location__title>B</h2>"
            b"<div class=store-location__text><p>2 B Street</p><p>Store Hours: 10-4</p></div></div>"
        )
        code, data, err = self._stores(html)
        self.assertEqual(code, 0, err)
        self.assertEqual([s["name"] for s in data["stores"]], ["A", "B"])
        self.assertEqual(data["stores"][0]["address"], "1 A Street")
        self.assertEqual(data["stores"][0]["hours"], ["9-5"])
        self.assertEqual(data["stores"][1]["address"], "2 B Street")

    def test_stores_stray_div_close_keeps_hours_or_fails_closed(self) -> None:
        variants = (
            # stray </div> inside the text block
            b"<div class=store-location><h2 class=store-location__title>A</h2><div class=store-location__info>"
            b"<div class=store-location__text><p>1 A Street</div><p>Store Hours: 9-5</p></div></div></div>",
            # stray </div> that closes the store container itself early
            b"<div class=store-location><h2 class=store-location__title>A</h2>"
            b"<div class=store-location__text><p>1 A Street</p></div></div><p>Store Hours: 9-5</p></div>",
        )
        tail = (
            b"<div class=store-location><h2 class=store-location__title>B</h2>"
            b"<div class=store-location__text><p>2 B Street</p><p>Store Hours: 10-4</p></div></div>"
        )
        for head in variants:
            code, data, err = self._stores(b"<main><div class=list>" + head + tail + b"</div></main>")
            if code == 0:
                stores = {s["name"]: s for s in data["stores"]}
                self.assertEqual(stores["A"]["hours"], ["9-5"], "A's hours must not be silently dropped")
                self.assertEqual(stores["B"]["hours"], ["10-4"])
            else:
                self.assertEqual(code, 6, err)

    def test_stores_unclosed_store_div_nesting_fails_closed(self) -> None:
        html = (
            b"<div class=store-location><h2 class=store-location__title>A</h2>"
            b"<div class=store-location__text><p>1 A Street</p>"
            b"<div class=store-location><h2 class=store-location__title>B</h2>"
            b"<div class=store-location__text><p>2 B Street</p></div></div>"
        )
        code, _data, err = self._stores(html)
        self.assertEqual(code, 6, err)

    def test_stores_unclosed_list_items_and_links_inside_store(self) -> None:
        html = (
            b"<div class=store-location><h2 class=store-location__title>A</h2>"
            b"<div class=store-location__text><p>1 A Street<ul><li>Store Hours:<li>Mon 9-5<li>Sun closed</ul>"
            b"<p><a href='tel:091234'>09 1234<a href='/pages/a'>Visit</div></div>"
            b"<div class=store-location><h2 class=store-location__title>B</h2>"
            b"<div class=store-location__text><p>2 B Street<p><em>Closed for renovation</em><p>Store Hours: 10-4</div></div>"
        )
        code, data, err = self._stores(html)
        self.assertEqual(code, 0, err)
        a, b = data["stores"]
        self.assertEqual((a["name"], a["address"], a["hours"]), ("A", "1 A Street", ["Mon 9-5", "Sun closed"]))
        self.assertEqual((a["phone"], a["url"]), ("09 1234", "https://www.dimples.co.nz/pages/a"))
        self.assertEqual((b["name"], b["address"], b["hours"], b["notes"]), ("B", "2 B Street", ["10-4"], ["Closed for renovation"]))
        self.assertIsNone(b["phone"])

    def test_stores_regional_heading_or_map_link_between_cards(self) -> None:
        # Recheck fixA #432: page chrome between two complete cards is not leaked store content.
        def card(name: str, addr: str, hours: str) -> str:
            return (
                f"<div class=store-location><h3 class=store-location__title>{name}</h3>"
                f"<div class=store-location__text><p>{addr}</p><p>Opening Hours: {hours}</p></div></div>"
            )
        auckland = card("Auckland", "25 Kent Street, Newmarket", "Mon-Sat 10am-5pm")
        hamilton = card("Hamilton", "10 Te Rapa Road", "Daily 10am-4pm")
        for between in ("<h2>Waikato stores</h2>", "<a href='/pages/map'>View all stores on a map</a>"):
            html = f"<main><div class=list>{auckland}{between}{hamilton}</div></main>".encode("utf-8")
            code, data, err = self._stores(html)
            self.assertEqual(code, 0, f"{between}: {err}")
            self.assertEqual([s["name"] for s in data["stores"]], ["Auckland", "Hamilton"])
            self.assertEqual(data["stores"][1]["hours"], ["Daily 10am-4pm"])
        # Store fields that escape into a heading or tel link still fail closed.
        for between in ("<h2 class=store-location__text>Store Hours: 9-5</h2>", "<a href='tel:091234'>09 1234</a>"):
            html = f"<main><div class=list>{auckland}{between}{hamilton}</div></main>".encode("utf-8")
            code, _data, err = self._stores(html)
            self.assertEqual(code, 6, f"{between}: {err}")

    def test_stores_field_text_between_cards_fails_closed(self) -> None:
        # final9 #432: a heading or link between cards is chrome only when it carries no
        # store field (hours, clock time, street address, phone, tel/map link).
        def card(name: str, addr: str, hours: str) -> str:
            return (
                f"<div class=store-location><h3 class=store-location__title>{name}</h3>"
                f"<div class=store-location__text><p>{addr}</p><p>Opening Hours: {hours}</p></div></div>"
            )
        auckland = card("Auckland", "25 Kent Street, Newmarket", "Mon-Sat 10am-5pm")
        hamilton = card("Hamilton", "10 Te Rapa Road", "Daily 10am-4pm")
        leaked = (
            "<h4>Hours: Sundays 10am\u20133pm</h4>",
            "<a href='/pages/queen-st'>12 Queen Street, Auckland</a>",
            "<h4>Sat 9:30\u20134:00</h4>",
            "<a href='/pages/tauranga'>5 Cameron Road</a>",
            "<h5>Ph 07 555 0202</h5>",
            "<h2 class=store-location__text>Store Hours: 9-5</h2>",
            "<a href='tel:091234'>09 1234</a>",
            "<h4>Hours: Sundays closed</h4>",
            "<h4>Weekend hours</h4>",
        )
        for between in leaked:
            html = f"<main><div class=list>{auckland}{between}{hamilton}</div></main>".encode("utf-8")
            code, _data, err = self._stores(html)
            self.assertEqual(code, 6, f"{between}: {err}")
        chrome = (
            "<h2>Waikato stores</h2>",
            "<div><h2>Waikato stores</h2></div>",
            "<a href='/pages/map'>View all stores on a map</a>",
            "<h2>Our 2 North Island stores</h2>",
            "<a href='/pages/contact'>Contact us</a>",
            "<h2>Holiday hours at all stores</h2>",
            "<a href='/pages/stores'>Store hours and locations</a>",
        )
        for between in chrome:
            html = f"<main><div class=list>{auckland}{between}{hamilton}</div></main>".encode("utf-8")
            code, data, err = self._stores(html)
            self.assertEqual(code, 0, f"{between}: {err}")
            self.assertEqual([s["name"] for s in data["stores"]], ["Auckland", "Hamilton"])
            self.assertEqual(data["stores"][1]["hours"], ["Daily 10am-4pm"])
        dl_card = lambda name, addr, hours: (
            f"<div class=store-location><h3 class=store-location__title>{name}</h3><dl class=store-location__text>"
            f"<dt>Address</dt><dd>{addr}</dd><dt>Opening Hours: {hours}</dt></dl></div>"
        )
        html = ("<main><div class=list>" + dl_card("Auckland", "25 Kent Street", "Mon-Sat 10am-5pm")
                + "<h2>Bay of Plenty stores</h2>" + dl_card("Tauranga", "5 Cameron Road", "Daily 10am-4pm") + "</div></main>").encode("utf-8")
        code, data, err = self._stores(html)
        self.assertEqual(code, 0, err)
        self.assertEqual([s["name"] for s in data["stores"]], ["Auckland", "Tauranga"])

    def test_stores_unusable_pages_exit_6(self) -> None:
        for html in (
            b"<html><body><div class='locations'><h2>Auckland</h2><p>1 Queen St</p></div></body></html>",
            b"<html><head><title>Just a moment...</title></head><body><div id=challenge>Checking your browser</div></body></html>",
            b"<div class=store-location><h2 class=store-location__title>Only Title</h2></div>",
            "<html><title>Caf\u00e9</title></html>".encode("latin-1"),
            b"<div class=store-location><h2 class=store-location__title>A</h2><h2 class=store-location__title>B</h2><p>x</p></div>",
        ):
            code, data, err = self._stores(html)
            self.assertEqual(code, 6, f"expected exit 6 for {html!r}, got {code}: {err}")
            self.assertIsNone(data)
            self.assertTrue(err.strip())

    def test_product_compare_at_price_rows(self) -> None:
        def detail(compare_at: object, price: object = 4999) -> dict:
            return cli.normalize_detail({
                "id": 1, "handle": "x", "title": "X", "price": price, "compare_at_price": compare_at, "available": True,
                "variants": [{"id": 2, "title": "D", "price": price, "compare_at_price": compare_at, "available": True}],
            })
        self.assertIsNone(detail(None)["compare_at_price"])
        self.assertEqual(detail(5999)["compare_at_price"], 59.99)
        self.assertIn(detail(4999)["compare_at_price"], (None, 49.99))
        self.assertIsNone(detail(-100)["compare_at_price"])

    def test_product_and_search_schema_failures_exit_6(self) -> None:
        url = "https://www.dimples.co.nz/products/test-item.js"
        for body in (b"<html><body>Not JSON</body></html>",
                     b'{"id": 1, "handle": "test-item", "title": "T", "price": 1e999, "variants": [{"id": 2, "price": 100}]}'):
            code, out, _err = _run_cli(["product", "test-item", "--json"], _FakeResponse(body, url=url))
            self.assertEqual(code, 6)
        search_url = "https://www.dimples.co.nz/search/suggest.json"
        code, out, err = _run_cli(["search", "cot", "--json"],
                                  _FakeResponse(b'{"resources": {"results": {"products": null}}}', url=search_url))
        self.assertEqual(code, 6, err)
        self.assertEqual(out, "")

    def test_entry_scripts_are_executable(self) -> None:
        for script_name in ("cli.py", "smoke_test.py", "test_contract.py"):
            mode = stat.S_IMODE((SKILL_DIR / "scripts" / script_name).stat().st_mode)
            self.assertEqual(mode, 0o755, f"{script_name} must be 0755, got {oct(mode)}")


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(DimplesRegressionTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    audit = run_contract_test(SKILL_DIR)
    return 0 if audit == 0 and result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
