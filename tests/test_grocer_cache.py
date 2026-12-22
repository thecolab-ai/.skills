"""grocer-nz must not pass off an old cached price file as current."""
import importlib.util
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

CLI_PATH = Path(__file__).resolve().parents[1] / "skills" / "grocer-nz" / "scripts" / "cli.py"
HOUR = 3600


def load_cli():
    spec = importlib.util.spec_from_file_location("grocer_cache_cli", CLI_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class GrocerCacheTests(unittest.TestCase):
    def setUp(self):
        self.cli = load_cli()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "public_prices_230.parquet"

    def cached(self, age_seconds: float) -> None:
        self.path.write_bytes(b"old")
        stamp = time.time() - age_seconds
        os.utime(self.path, (stamp, stamp))

    def fetch(self, **kwargs):
        with mock.patch.object(self.cli, "http_get", return_value=b"new") as get:
            self.cli.download("https://assets-prod.grocer.nz/x", self.path, **kwargs)
        return get.call_count, self.path.read_bytes()

    def test_old_file_is_downloaded_again_without_refresh(self):
        self.cached(90 * 24 * HOUR)
        self.assertEqual(self.fetch(), (1, b"new"))
        self.assertEqual(self.fetch(), (0, b"new"))

    def test_expiry_boundary_and_future_timestamp(self):
        for age, calls in ((7.9 * HOUR, 0), (8.1 * HOUR, 1), (-HOUR, 1)):
            with self.subTest(age=age):
                self.cached(age)
                self.assertEqual(self.fetch()[0], calls)

    def test_failed_or_empty_download_never_returns_the_expired_file(self):
        error = self.cli.nzfetch.FetchError
        for outcome in ({"side_effect": error("HTTP 503")}, {"return_value": b""}):
            with self.subTest(outcome=outcome):
                self.cached(9 * HOUR)
                with mock.patch.object(self.cli, "http_get", **outcome), self.assertRaises(error):
                    self.cli.download("https://assets-prod.grocer.nz/x", self.path)
                self.assertFalse(self.cli.cache_is_fresh(self.path))

    def test_truncated_download_never_replaces_the_cache(self):
        """Regression: a body cut off at 13 of 100 declared bytes was cached as fresh."""

        class Truncated:
            headers = {"Content-Type": "application/octet-stream", "Content-Length": "100"}

            def __init__(self):
                self.body = b"PAR1 partial!"

            def read(self, size=-1):
                chunk, self.body = self.body[:size], self.body[size:]
                return chunk

            def geturl(self):
                return "https://assets-prod.grocer.nz/x"

        self.cached(9 * HOUR)
        nzfetch = self.cli.nzfetch
        proxy_free = {k: v for k, v in os.environ.items() if k not in ("FETCH_PROXY", "HTTPS_PROXY", "https_proxy")}
        with mock.patch.dict(os.environ, proxy_free, clear=True), \
                mock.patch.object(nzfetch.urllib.request, "build_opener") as build_opener:
            build_opener.return_value.open.side_effect = lambda *a, **k: Truncated()
            with self.assertRaisesRegex(nzfetch.FetchError, "incomplete read"):
                self.cli.download("https://assets-prod.grocer.nz/x", self.path)
        self.assertEqual(self.path.read_bytes(), b"old")
        self.assertFalse(self.cli.cache_is_fresh(self.path))

    def test_retrieved_at_is_the_download_time_not_now(self):
        self.path.write_bytes(b"x")
        os.utime(self.path, (1_700_000_000, 1_700_000_000))
        self.assertEqual(self.cli.file_retrieved_at(self.path), "2023-11-14T22:13:20Z")

    def test_price_date_is_the_nz_date_with_its_age(self):
        now = datetime(2026, 12, 22, 1, 0, tzinfo=timezone.utc)
        # 16:55 UTC on 7 December is already 8 December in New Zealand.
        row = {"updated_at": "2026-12-07T16:55:34+00:00"}
        self.assertEqual(self.cli.price_date(row["updated_at"], now), ("2026-12-08", 14))
        self.assertEqual(self.cli.price_date(None), (None, None))
        self.assertEqual(
            self.cli.price_date_label({"price_date": "2026-12-08", "price_age_days": 14}),
            "price date 2026-12-08 (14 days old)",
        )

    def test_network_failure_is_a_message_not_a_traceback(self):
        cli = self.cli
        for error, code in ((cli.nzfetch.Blocked("x"), 4), (cli.nzfetch.FetchError("x"), 5)):
            with self.subTest(code=code), mock.patch.object(cli, "con", side_effect=error), \
                 mock.patch.object(sys, "stderr"), self.assertRaises(SystemExit) as caught:
                cli.main(["stores"])
            self.assertEqual(caught.exception.code, code)


if __name__ == "__main__":
    unittest.main()
