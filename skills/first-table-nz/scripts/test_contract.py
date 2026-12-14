#!/usr/bin/env python3
"""Deterministic repository and parser/CLI contract tests for first-table-nz."""
from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
CLI_PATH = SKILL_DIR / "scripts" / "cli.py"

sys.path.insert(0, str(REPO_ROOT / "lib"))
from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    spec = importlib.util.spec_from_file_location("first_table_cli_contract", CLI_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI_PATH), *args],
        capture_output=True,
        text=True,
        cwd=str(SKILL_DIR),
        timeout=10,
        check=False,
    )


class FirstTableContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cli = _load_cli()

    def test_next_data_preserves_quot_and_amp_without_html_unescape(self) -> None:
        payload = {
            "props": {
                "pageProps": {
                    "page": {
                        "className": "City",
                        "id": 1,
                        "title": 'Bob &quot;The Chef&quot; &amp; Co',
                        "slug": "auckland",
                    }
                }
            }
        }
        doc = (
            '<html><body><script id="__NEXT_DATA__" type="application/json">'
            + json.dumps(payload)
            + "</script></body></html>"
        )
        with mock.patch.object(self.cli, "http_json_or_text", return_value=(None, doc, 200)):
            parsed = self.cli.next_data("https://www.firsttable.co.nz/auckland")
        self.assertEqual(
            parsed["props"]["pageProps"]["page"]["title"],
            "Bob &quot;The Chef&quot; &amp; Co",
        )

    def test_next_data_accepts_neighboring_valid_script_variants(self) -> None:
        cases = [
            (
                "standard_double_quotes",
                '<html><body><script id="__NEXT_DATA__" type="application/json">'
                '{"props":{"pageProps":{"page":{"className":"City","id":1,"title":"Auckland"}}}}'
                "</script></body></html>",
                1,
            ),
            (
                "spaced_attrs_double_quotes",
                '<html><body><script id = "__NEXT_DATA__" type = "application/json; charset=utf-8">'
                '{"props":{"pageProps":{"page":{"className":"City","id":2,"title":"Wellington"}}}}'
                "</script></body></html>",
                2,
            ),
            (
                "spaced_attrs_single_quotes_reordered",
                "<html><body><script>var a = 1 < 2;</script>"
                "<script type = 'application/json' id = '__NEXT_DATA__' nonce='n1'>"
                '{"props":{"pageProps":{"page":{"className":"City","id":3,"title":"Nelson"}}}}'
                "</script></body></html>",
                3,
            ),
        ]
        for label, doc, expected_id in cases:
            with self.subTest(label=label):
                with mock.patch.object(self.cli, "http_json_or_text", return_value=(None, doc, 200)):
                    parsed = self.cli.next_data("https://www.firsttable.co.nz/auckland")
                self.assertEqual(parsed["props"]["pageProps"]["page"]["id"], expected_id)

    def test_next_data_rejects_non_finite_json_constants(self) -> None:
        for constant in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(constant=constant):
                doc = (
                    '<html><body><script id="__NEXT_DATA__" type="application/json">'
                    f'{{"props":{{"pageProps":{{"page":{{"id":1,"rating":{constant}}}}}}}}}'
                    "</script></body></html>"
                )
                with mock.patch.object(self.cli, "http_json_or_text", return_value=(None, doc, 200)):
                    with self.assertRaises(SystemExit) as ctx:
                        self.cli.next_data("https://www.firsttable.co.nz/auckland")
                self.assertEqual(ctx.exception.code, 6)

    def test_http_json_rejects_non_finite_and_print_rows_forbids_nan(self) -> None:
        with mock.patch.object(
            self.cli.nzfetch,
            "fetch_bytes",
            return_value=(b'{"data":{"rating":NaN}}', "application/json", "https://stellate.firsttable.net/graphql"),
        ):
            with self.assertRaises(SystemExit) as ctx:
                self.cli.http_json_or_text("https://stellate.firsttable.net/graphql", data=b"{}")
        self.assertEqual(ctx.exception.code, 6)

        with self.assertRaises(SystemExit) as ctx:
            self.cli.print_rows({"rating": float("nan")}, as_json=True)
        self.assertEqual(ctx.exception.code, 6)

    def test_availability_non_int_and_invalid_ids_exit_2_without_traceback(self) -> None:
        for bad_ids in (["not-an-id"], ["1142,abc"], [","], ["0"], ["1142,-5"]):
            with self.subTest(ids=bad_ids):
                res = _run_cli("availability", *bad_ids, "--json")
                self.assertEqual(res.returncode, 2, msg=f"stderr={res.stderr!r}")
                self.assertNotIn("Traceback", res.stderr)
                self.assertIn("error:", res.stderr.lower())

    def test_availability_non_positive_limit_exits_2(self) -> None:
        for bad_limit in ("0", "-1"):
            with self.subTest(limit=bad_limit):
                res = _run_cli("availability", "1142", "--limit", bad_limit, "--json")
                self.assertEqual(res.returncode, 2, msg=f"stderr={res.stderr!r}")
                self.assertNotIn("Traceback", res.stderr)

    def test_availability_honors_limit_in_json_and_human_modes(self) -> None:
        fake_items = [
            {
                "restaurantId": 1142,
                "available": True,
                "dataStatus": "LIVE",
                "syncStatus": "COMPLETE",
                "syncTime": "2026-05-25T00:00:00Z",
                "syncExpires": "2026-05-25T01:00:00Z",
                "availableTimes": [
                    {
                        "date": "2026-05-25",
                        "time": f"17:{i:02d}",
                        "session": "dinner",
                        "available": i != 1,
                        "deal": "50% off",
                    }
                    for i in range(5)
                ],
            }
        ]
        # JSON mode honors --limit
        with mock.patch.object(self.cli, "fetch_availability", return_value=(fake_items, False)) as mocked:
            buf = io.StringIO()
            args = type(
                "Args",
                (),
                {
                    "ids": ["1142"],
                    "date": "2026-05-25",
                    "people": 2,
                    "available_only": False,
                    "limit": 2,
                    "json": True,
                    "no_refresh": True,
                    "max_wait": 1.0,
                    "poll_interval": 1.0,
                },
            )()
            with mock.patch("sys.stdout", buf):
                self.cli.cmd_availability(args)
            mocked.assert_called_once()
            self.assertEqual(mocked.call_args.args[0], [1142])
            payload = json.loads(buf.getvalue())
            self.assertEqual(len(payload["results"][0]["slots"]), 2)
            self.assertEqual([s["time"] for s in payload["results"][0]["slots"]], ["17:00", "17:01"])

        # JSON mode with --available-only filters before applying --limit
        with mock.patch.object(self.cli, "fetch_availability", return_value=(fake_items, False)):
            buf = io.StringIO()
            args = type(
                "Args",
                (),
                {
                    "ids": ["1142,1698"],
                    "date": "2026-05-25",
                    "people": 2,
                    "available_only": True,
                    "limit": 2,
                    "json": True,
                    "no_refresh": True,
                    "max_wait": 1.0,
                    "poll_interval": 1.0,
                },
            )()
            with mock.patch("sys.stdout", buf):
                self.cli.cmd_availability(args)
            payload = json.loads(buf.getvalue())
            self.assertEqual([s["time"] for s in payload["results"][0]["slots"]], ["17:00", "17:02"])
            self.assertEqual(payload["no_data_ids"], [1698])

        # Human mode honors --limit
        with mock.patch.object(self.cli, "fetch_availability", return_value=(fake_items, False)):
            buf = io.StringIO()
            args = type(
                "Args",
                (),
                {
                    "ids": ["1142"],
                    "date": "2026-05-25",
                    "people": 2,
                    "available_only": False,
                    "limit": 2,
                    "json": False,
                    "no_refresh": True,
                    "max_wait": 1.0,
                    "poll_interval": 1.0,
                },
            )()
            with mock.patch("sys.stdout", buf):
                self.cli.cmd_availability(args)
            slot_lines = [line for line in buf.getvalue().splitlines() if line.startswith("  ")]
            self.assertEqual(len(slot_lines), 2)

    def test_cities_fails_closed_on_no_recognizable_cities_and_error_html(self) -> None:
        empty_home = (
            '<html><body><script id="__NEXT_DATA__" type="application/json">'
            '{"props":{"pageProps":{"page":{"className":"Home"}}}}'
            "</script></body></html>"
        )
        for label, doc in (
            ("no_city_pages", empty_home),
            ("empty_html", ""),
            ("error_html", "<html><body>502 Bad Gateway</body></html>"),
        ):
            with self.subTest(label=label):
                with mock.patch.object(self.cli, "http_json_or_text", return_value=(None, doc, 200)):
                    buf = io.StringIO()
                    with mock.patch("sys.stdout", buf), mock.patch("sys.stderr", io.StringIO()):
                        with self.assertRaises(SystemExit) as ctx:
                            self.cli.cmd_cities(type("Args", (), {"json": True})())
                self.assertEqual(ctx.exception.code, 6)
                self.assertEqual(buf.getvalue(), "")

    def test_cities_succeeds_with_valid_city_payload(self) -> None:
        home_html = (
            '<html><body><script id="__NEXT_DATA__" type="application/json">'
            '{"props":{"pageProps":{"page":{"className":"Home","links":["/auckland"]}}}}'
            "</script></body></html>"
        )
        auckland_html = (
            '<html><body><script id="__NEXT_DATA__" type="application/json">'
            '{"props":{"pageProps":{"page":{"className":"City","id":1,"title":"Auckland",'
            '"slug":"auckland","restaurantCount":120,"timeZone":"Pacific/Auckland"}}}}'
            "</script></body></html>"
        )
        non_city_html = (
            '<html><body><script id="__NEXT_DATA__" type="application/json">'
            '{"props":{"pageProps":{"page":{"className":"Page"}}}}'
            "</script></body></html>"
        )

        def fake_fetch(url: str, **_kwargs):
            if url == self.cli.SITE + "/":
                return None, home_html, 200
            if url == self.cli.SITE + "/auckland":
                return None, auckland_html, 200
            return None, non_city_html, 200

        with mock.patch.object(self.cli, "http_json_or_text", side_effect=fake_fetch):
            buf = io.StringIO()
            with mock.patch("sys.stdout", buf), mock.patch("sys.stderr", io.StringIO()):
                self.cli.cmd_cities(type("Args", (), {"json": True})())
        rows = json.loads(buf.getvalue())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], 1)
        self.assertEqual(rows[0]["slug"], "auckland")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(FirstTableContractTests)
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if not outcome.wasSuccessful():
        raise SystemExit(1)
    raise SystemExit(run_contract_test(SKILL_DIR))
