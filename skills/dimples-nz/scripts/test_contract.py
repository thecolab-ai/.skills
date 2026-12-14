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

    def test_http_403_and_429_exit_4_blocked(self) -> None:
        url = "https://www.dimples.co.nz/pages/stores"
        for status in (403, 429):
            error = cli.urllib.error.HTTPError(url, status, "denied", {}, io.BytesIO(b"denied"))

            class _DeniedOpener:
                def open(self, request: object, timeout: int) -> _FakeResponse:
                    raise error

            stdout, stderr = io.StringIO(), io.StringIO()
            with (
                patch.object(cli.urllib.request, "build_opener", return_value=_DeniedOpener()),
                contextlib.redirect_stdout(stdout),
                contextlib.redirect_stderr(stderr),
            ):
                code = cli.main(["stores", "--json"])
            self.assertEqual(code, 4, f"expected blocked exit 4 for HTTP {status}, got {code}")
            self.assertEqual(stdout.getvalue(), "")
            self.assertNotIn("Traceback", stderr.getvalue())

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

    def test_stores_invalid_utf8_exits_6(self) -> None:
        url = "https://www.dimples.co.nz/pages/store-locator"
        code, out, err = _run_cli(["stores", "--json"], _FakeResponse("<html><title>Caf\u00e9</title></html>".encode("latin-1"), url=url))
        self.assertEqual(code, 6, err)
        self.assertEqual(out, "")
        self.assertNotIn("Traceback", err)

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
