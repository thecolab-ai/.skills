"""grocer-nz must not pass off an old cached price file as current."""
import contextlib
import importlib.util
import io
import json
import os
import struct
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

CLI_PATH = Path(__file__).resolve().parents[1] / "skills" / "grocer-nz" / "scripts" / "cli.py"
HOUR = 3600
OLD, NEW = b"PAR1 old PAR1", b"PAR1 new PAR1"


def database(blocks: int = 2, block_size: int = 4096) -> bytes:
    """The start of a DuckDB file, then its blocks. The second header is the newer one."""
    first = (struct.pack("<Q", 0) + b"DUCK").ljust(4096, b"\0")
    headers = [struct.pack("<6Q", 0, turn, 0, 0, count, block_size).ljust(4096, b"\0") for turn, count in ((1, 1), (2, blocks))]
    return first + b"".join(headers) + bytes(blocks * (block_size or 262144))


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
        self.path.write_bytes(OLD)
        stamp = time.time() - age_seconds
        os.utime(self.path, (stamp, stamp))

    def fetch(self, **kwargs):
        with mock.patch.object(self.cli, "http_get", return_value=NEW) as get:
            self.cli.download("https://assets-prod.grocer.nz/x", self.path, **kwargs)
        return get.call_count, self.path.read_bytes()

    def test_old_file_is_downloaded_again_without_refresh(self):
        self.cached(90 * 24 * HOUR)
        self.assertEqual(self.fetch(), (1, NEW))
        self.assertEqual(self.fetch(), (0, NEW))

    def test_expiry_boundary_and_future_timestamp(self):
        for age, calls in ((7.9 * HOUR, 0), (8.1 * HOUR, 1), (-HOUR, 1)):
            with self.subTest(age=age):
                self.cached(age)
                self.assertEqual(self.fetch()[0], calls)

    def test_failed_or_empty_download_never_returns_the_expired_file(self):
        error = self.cli.nzfetch.FetchError
        # Regression: an error page sent as a success was kept as this store's prices for eight hours.
        for outcome in ({"side_effect": error("HTTP 503")}, {"return_value": b""}, {"return_value": b"<html>busy</html>"}):
            with self.subTest(outcome=outcome):
                self.cached(9 * HOUR)
                with mock.patch.object(self.cli, "http_get", **outcome), self.assertRaises(error):
                    self.cli.download("https://assets-prod.grocer.nz/x", self.path)
                self.assertFalse(self.cli.cache_is_fresh(self.path))

    def test_a_database_cut_short_is_refused_and_a_saved_one_is_replaced(self):
        """Regression: DuckDB's marker is in the first 12 bytes, so half a file was kept and failed for eight hours."""
        cli, path = self.cli, self.path.with_name("base.duckdb")
        whole = database()
        self.assertTrue(cli.is_data_file(whole, path))
        self.assertTrue(cli.is_data_file(database(block_size=0), path))
        for cut in (12, 5000, 12288, len(whole) - 1):
            with self.subTest(cut=cut), mock.patch.object(cli, "http_get", return_value=whole[:cut]), \
                 self.assertRaisesRegex(cli.nzfetch.FetchError, "not a complete duckdb file"):
                cli.download("https://assets-prod.grocer.nz/x", path)
            self.assertFalse(path.exists())
        path.write_bytes(whole[:-1])
        with mock.patch.object(cli, "http_get", return_value=whole) as get:
            for _ in range(2):
                cli.download("https://assets-prod.grocer.nz/x", path)
        self.assertEqual((get.call_count, path.read_bytes()), (1, whole))

    def test_a_file_duckdb_cannot_read_is_an_error_and_is_dropped(self):
        cli = self.cli

        kinds = {"Error": type("Error", (Exception,), {})}
        for name in ("IOException", "SerializationException", "FatalException", "ParserException"):
            kinds[name] = type(name, (kinds["Error"],), {})
        broken = mock.MagicMock()
        for name, argv, dropped in (
            ("Error", ["stores", "--json"], True),  # what DuckDB 2.0.1 raises for a bad checksum or Parquet footer
            ("IOException", ["stores", "--json"], True),
            ("Error", ["query", "select 1", "--json"], True),
            ("ParserException", ["query", "select 1", "--json"], False),
        ):
            def execute(sql, *_, name=name, argv=argv):
                if argv[0] == "stores" or sql == "select 1":
                    raise kinds[name]("Corrupt database file\nmore")
                return mock.DEFAULT

            broken.execute.side_effect = execute
            self.path.write_bytes(NEW)
            cli.USED.add(self.path)
            out = io.StringIO()
            with self.subTest(name=name, argv=argv), mock.patch.object(cli, "duckdb", mock.Mock(**kinds)), \
                 mock.patch.object(cli, "con", return_value=broken), mock.patch.object(cli, "resolve_store_ids", return_value=[]), \
                 contextlib.redirect_stderr(out), self.assertRaises(SystemExit) as caught:
                cli.main(argv)
            self.assertEqual(self.path.exists(), not dropped)
            if dropped:
                self.assertEqual((caught.exception.code, json.loads(out.getvalue())["error"]), (5, "source_unavailable"))
            else:
                self.assertIn("query error", str(caught.exception.code))
        # Regression: a refused query (then "--limit -1") was taken for a damaged download, and the good copy was deleted.
        binder = type("BinderException", (kinds["Error"],), {})
        self.path.write_bytes(NEW)
        cli.USED.add(self.path)
        out = io.StringIO()
        with mock.patch.object(cli, "duckdb", mock.Mock(**kinds)), mock.patch.object(cli, "con", side_effect=binder("no such column")), \
             contextlib.redirect_stderr(out), self.assertRaises(SystemExit) as caught:
            cli.main(["stores", "--json"])
        self.assertEqual((caught.exception.code, json.loads(out.getvalue())["error"], self.path.exists()), (6, "query_failed", True))
        # Regression: a full disk or an unwritable spill folder also deleted good copies. DuckDB spills beside the database, so it can name that file.
        kinds["OutOfMemoryException"] = type("OutOfMemoryException", (kinds["Error"],), {})
        for kind, words in (("IOException", 'Failed to create directory "/x/spill": File exists'), ("OutOfMemoryException", "failed to allocate"),
                            ("IOException", f'Could not write file "{self.path}.tmp/duckdb_temp_storage-0.tmp": No space left on device')):
            for argv in (["stores", "--json"], ["query", "select 1", "--json"]):
                out = io.StringIO()
                broken.execute.side_effect = lambda sql, *_: (_ for _ in ()).throw(kinds[kind](f"{kind}: {words}")) if argv[0] == "stores" or sql == "select 1" else mock.DEFAULT
                with self.subTest(words=words, argv=argv), mock.patch.object(cli, "duckdb", mock.Mock(**kinds)), mock.patch.object(cli, "con", return_value=broken), \
                     mock.patch.object(cli, "resolve_store_ids", return_value=[]), contextlib.redirect_stderr(out), self.assertRaises(SystemExit) as caught:
                    cli.main(argv)
                self.assertTrue(self.path.exists())
                self.assertEqual((caught.exception.code, json.loads(out.getvalue())["error"]), (1, "local_failure"))
        # What the user's own query may not read is the query's fault.
        kinds["PermissionException"] = type("PermissionException", (kinds["Error"],), {})
        broken.execute.side_effect = lambda sql, *_: (_ for _ in ()).throw(kinds["PermissionException"]("file system operations are disabled")) if sql == "select 1" else mock.DEFAULT
        with mock.patch.object(cli, "duckdb", mock.Mock(**kinds)), mock.patch.object(cli, "con", return_value=broken), \
             mock.patch.object(cli, "resolve_store_ids", return_value=[]), self.assertRaises(SystemExit) as caught:
            cli.main(["query", "select 1", "--json"])
        self.assertIn("query error", str(caught.exception.code))
        # Only the file DuckDB names is dropped.
        other = self.path.with_name("base.duckdb")
        for path in (self.path, other):
            path.write_bytes(NEW)
            cli.USED.add(path)
        with mock.patch.object(cli, "duckdb", mock.Mock(**kinds)), mock.patch.object(sys, "stderr"), self.assertRaises(SystemExit), \
             mock.patch.object(cli, "con", side_effect=kinds["Error"](f"Footer length error in file '{self.path}'")):
            cli.main(["stores"])
        self.assertEqual((self.path.exists(), other.exists()), (False, True))
        # Any other fault is still raised as it is.
        with mock.patch.object(cli, "con", side_effect=KeyError("x")), self.assertRaises(KeyError):
            cli.main(["stores"])

    def test_a_file_that_cannot_be_saved_is_a_local_failure(self):
        # Regression: a read-only or full cache folder ended in a traceback.
        cli = self.cli
        self.path.write_bytes(OLD)
        for call in ("write_bytes", "mkdir", "replace"):
            for argv in (["--refresh", "stores", "--json"], ["--refresh", "stores"]):
                out = io.StringIO()
                with self.subTest(call=call, argv=argv), mock.patch.object(cli, "http_get", return_value=NEW), mock.patch.object(cli, "is_data_file", return_value=True), \
                     mock.patch.object(cli, "con", side_effect=lambda force: cli.download("https://assets-prod.grocer.nz/x", self.path, force=force)), \
                     mock.patch.object(cli.pathlib.Path, call, side_effect=OSError(28, "No space left on device", "/x/y.part")), \
                     contextlib.redirect_stderr(out), self.assertRaises(SystemExit) as caught:
                    cli.main(argv)
                self.assertEqual((caught.exception.code, self.path.read_bytes()), (1, OLD))
                self.assertIn("No space left on device", json.loads(out.getvalue())["message"] if "--json" in argv else out.getvalue())

    def test_a_full_disk_during_a_refresh_is_a_json_error_for_every_command(self):
        """Regression: a full cache volume ended in a traceback. Only the disk is faked, so the real save path runs."""
        cli, cache = self.cli, self.path.parent
        saved = cache / "base_v3.duckdb"
        old, new = database(), database(blocks=3)
        real_open = io.open

        def full_disk(file, mode="r", *args, **kwargs):
            handle = real_open(file, mode, *args, **kwargs)
            if "w" in mode:
                write = handle.write

                def part_then_full(body):
                    write(body[:4096])
                    raise OSError(28, "No space left on device")

                handle = mock.MagicMock(wraps=handle)
                handle.__enter__.return_value = handle
                handle.__exit__.side_effect = lambda *_: handle.close()
                handle.write.side_effect = part_then_full
            return handle

        for argv in (["stores"], ["search", "milk"], ["barcode", "9415007000000"], ["prices", "5", "--store-id", "230"], ["history", "5"], ["product", "5"], ["query", "select 1"]):
            saved.write_bytes(old)
            out, err = io.StringIO(), io.StringIO()
            with self.subTest(argv=argv), mock.patch.object(cli, "CACHE", cache), mock.patch.object(cli, "duckdb", mock.Mock(Error=type("Error", (Exception,), {}))), \
                 mock.patch.object(cli, "http_get", return_value=new) as get, mock.patch.object(io, "open", side_effect=full_disk), \
                 contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as caught:
                cli.main(["--refresh", *argv, "--json"])
            found = json.loads(err.getvalue())
            self.assertEqual((get.call_count, caught.exception.code, found["error"], out.getvalue()), (1, 1, "local_failure", ""))
            self.assertIn("No space left on device", found["message"])
            self.assertEqual((saved.read_bytes(), list(cache.glob("*.part"))), (old, []))

    def test_bad_numbers_are_refused_before_anything_is_read(self):
        cli = self.cli
        for argv in (["stores", "--limit", "-1"], ["stores", "--limit", "0"], ["prices", "5", "--limit", "9" * 25], ["history", "5", "--limit", "x"],
                     ["search", "milk", "--offset", "-1"], ["prices", "-5"], ["history", "9" * 25], ["query", "select 1", "--store-id", "0"]):
            with self.subTest(argv=argv), mock.patch.object(cli, "con") as con, mock.patch.object(cli, "meili_search") as search, \
                 mock.patch.object(sys, "stderr"), self.assertRaises(SystemExit) as caught:
                cli.main(argv)
            self.assertEqual((caught.exception.code, con.called, search.called), (2, False, False))

    def test_an_empty_reply_keeps_the_wait_the_source_asked_for(self):
        cli = self.cli
        for body in (b"", b"<html>busy</html>"):
            with self.subTest(body=body), mock.patch.object(cli, "http_get", return_value=body), \
                 mock.patch.object(cli.nzfetch, "earlier_wait", return_value="120"), self.assertRaises(cli.nzfetch.FetchError) as caught:
                cli.download("https://assets-prod.grocer.nz/x", self.path)
            self.assertEqual(caught.exception.retry_after, "120")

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
        self.assertEqual(self.path.read_bytes(), OLD)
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

    def test_json_names_the_stores_that_were_not_checked(self):
        """Regression: a store with no price file was only named on stderr, so [] read as "no price anywhere"."""
        cli = self.cli
        hit = {"id": 5461, "name": "Milk", "stores": [230, 307]}
        for argv in (["prices", "5461"], ["search", "milk"]):
            out = io.StringIO()
            with mock.patch.object(cli, "con"), mock.patch.object(cli, "rows_to_dicts", return_value=[]), \
                 mock.patch.object(cli, "resolve_store_ids", return_value=[230, 307]), \
                 mock.patch.object(cli, "price_file", side_effect=lambda sid, force=False: self.path if sid == 230 else None), \
                 mock.patch.object(cli, "read_parquet_sql", return_value="x"), mock.patch.object(cli, "decorate_barcodes"), \
                 mock.patch.object(cli, "meili_search", return_value={"estimatedTotalHits": 1, "hits": [dict(hit)]}), \
                 mock.patch.object(sys, "stderr"), contextlib.redirect_stdout(out):
                cli.main([*argv, "--store-id", "230", "--store-id", "307", "--json"])
            found = json.loads(out.getvalue())
            self.assertEqual((found["stores_checked"], found["stores_not_checked"]), ([230], [307]), argv)
            self.assertEqual(found.get("prices", []), [])

    def test_a_block_that_asks_for_a_wait_is_not_a_missing_file(self):
        cli = self.cli
        for wait, missing in ((None, True), ("120", False)):
            error = cli.nzfetch.Blocked("blocked after 1 attempt(s) (HTTP 403)")
            error.retry_after = wait
            self.assertEqual(cli._is_missing(error), missing)
        out = io.StringIO()
        with mock.patch.object(cli, "con", side_effect=error), contextlib.redirect_stderr(out), self.assertRaises(SystemExit) as caught:
            cli.main(["stores", "--json"])
        self.assertEqual((caught.exception.code, json.loads(out.getvalue())["retry_after"]), (4, "120"))

    def test_network_failure_is_a_message_not_a_traceback(self):
        cli = self.cli
        for error, code in ((cli.nzfetch.Blocked("x"), 4), (cli.nzfetch.FetchError("x"), 5)):
            with self.subTest(code=code), mock.patch.object(cli, "con", side_effect=error), \
                 mock.patch.object(sys, "stderr"), self.assertRaises(SystemExit) as caught:
                cli.main(["stores"])
            self.assertEqual(caught.exception.code, code)


if __name__ == "__main__":
    unittest.main()
