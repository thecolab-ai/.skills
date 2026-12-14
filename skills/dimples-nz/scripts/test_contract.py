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
