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


# ---------------------------------------------------------------------------
# Offline regression table (Hawk review #482). Every row drives cli.main() with
# nzfetch.fetch_bytes patched to local fixtures; no network is used.
# ---------------------------------------------------------------------------

def _nd(payload_text: str, attrs: str = 'id="__NEXT_DATA__" type="application/json"') -> bytes:
    return f"<html><body><script {attrs}>{payload_text}</script></body></html>".encode()


def _page(page: dict) -> bytes:
    return _nd(json.dumps({"props": {"pageProps": {"page": page}}}))


def _city(cid: int, slug: str, title: str) -> bytes:
    return _page({"className": "City", "id": cid, "title": title, "slug": slug,
                  "restaurantCount": 10, "timeZone": "Pacific/Auckland"})


HOME = _page({"className": "Home", "links": ["/auckland", "/wellington"]})
NON_CITY = _page({"className": "Page"})
SITE = "https://www.firsttable.co.nz"


def _rate_limited(url: str) -> Exception:
    return _NZ.RateLimited(f"{url} rate-limited after 1 attempt(s); retry later.")


def _http_error(url: str, status: int) -> Exception:
    import urllib.error
    try:
        raise _NZ.FetchError(f"HTTP {status} from {url}") from urllib.error.HTTPError(url, status, "x", None, None)  # type: ignore[arg-type]
    except _NZ.FetchError as exc:
        return exc


_NZ = None  # set in setUpClass of the regression class


def _router(pages: dict, default, graphql=None):
    """pages: url -> bytes | Exception | callable(url)->...; default applies to any other URL."""

    def fake(url, *, data=None, **_kw):
        if data is not None:
            if graphql is None:
                raise AssertionError("unexpected GraphQL call")
            result = graphql(json.loads(data.decode()))
            if isinstance(result, Exception):
                raise result
            body, ctype = result
            return body, ctype, url
        item = pages.get(url, default)
        if callable(item) and not isinstance(item, bytes):
            item = item(url)
        if isinstance(item, Exception):
            raise item
        return item, "text/html; charset=utf-8", url

    return fake


def _gql_json(obj) -> tuple[bytes, str]:
    return json.dumps(obj).encode(), "application/json"


class FirstTableRegressionTable(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        global _NZ
        cls.cli = _load_cli()
        _NZ = cls.cli.nzfetch

    def run_main(self, argv, fetch):
        out, err = io.StringIO(), io.StringIO()
        code = 0
        with mock.patch.object(self.cli.nzfetch, "fetch_bytes", side_effect=fetch), \
                mock.patch.object(self.cli.time, "sleep", lambda *_a: None), \
                mock.patch.object(sys, "argv", ["cli.py", *argv]), \
                mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
            try:
                code = self.cli.main()
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
        self.assertNotIn("Traceback", err.getvalue())
        return code, out.getvalue(), err.getvalue()

    # -- cities: aggregation must never exit 0 when a city page failed -------
    def test_cities_failures_are_aggregated_with_most_severe_exit(self) -> None:
        rl, h500 = _rate_limited, (lambda u: _http_error(u, 500))
        inf = _nd('{"props":{"pageProps":{"page":{"className":"City","id":1,"rating":Infinity}}}}')
        ok_auck = {SITE + "/": HOME, SITE + "/auckland": _city(1, "auckland", "Auckland")}
        cases = [
            # label, pages, default, expected exit
            ("all_city_pages_429", {SITE + "/": HOME}, rl, 4),
            ("one_ok_rest_429", ok_auck, rl, 4),
            ("one_ok_one_429_rest_non_city", {**ok_auck, SITE + "/wellington": rl}, NON_CITY, 4),
            ("one_ok_one_http500_rest_non_city", {**ok_auck, SITE + "/wellington": h500}, NON_CITY, 5),
            ("one_ok_one_blocked_rest_non_city",
             {**ok_auck, SITE + "/nelson": _NZ.Blocked("blocked (bot-challenge interstitial)")}, NON_CITY, 4),
            ("one_ok_one_infinity_rest_non_city", {**ok_auck, SITE + "/wellington": inf}, NON_CITY, 6),
            ("http500_and_infinity_mix", {**ok_auck, SITE + "/wellington": h500, SITE + "/nelson": inf}, NON_CITY, 5),
            ("429_http500_infinity_mix",
             {**ok_auck, SITE + "/wellington": h500, SITE + "/nelson": inf, SITE + "/otago": rl}, NON_CITY, 4),
            ("every_city_page_infinity", {SITE + "/": HOME}, inf, 6),
            ("homepage_429", {SITE + "/": rl}, NON_CITY, 4),
            ("homepage_http500", {SITE + "/": h500}, NON_CITY, 5),
        ]
        for label, pages, default, expected in cases:
            with self.subTest(label=label):
                code, out, err = self.run_main(["cities", "--json"], _router(pages, default))
                self.assertEqual(code, expected, msg=err)
                self.assertEqual(out, "", msg="no truncated list may be emitted on failure")
                self.assertIn("error:", err)

    def test_cities_valid_rows_still_succeed(self) -> None:
        two = {SITE + "/": HOME, SITE + "/auckland": _city(1, "auckland", "Auckland"),
               SITE + "/wellington": _city(2, "wellington", "Wellington")}
        cases = [
            ("two_cities_rest_non_city", two, NON_CITY, [1, 2]),
            ("two_cities_rest_404", two, (lambda u: _http_error(u, 404)), [1, 2]),
            ("two_cities_rest_410", two, (lambda u: _http_error(u, 410)), [1, 2]),
            ("one_city_rest_non_city", {SITE + "/": HOME, SITE + "/auckland": _city(1, "auckland", "Auckland")},
             NON_CITY, [1]),
            ("city_without_id_skipped", {**two, SITE + "/nelson": _page({"className": "City", "title": "x"})},
             NON_CITY, [1, 2]),
        ]
        for label, pages, default, ids in cases:
            with self.subTest(label=label):
                code, out, err = self.run_main(["cities", "--json"], _router(pages, default))
                self.assertEqual(code, 0, msg=err)
                self.assertEqual([r["id"] for r in json.loads(out)], ids)
                self.assertEqual(err, "", msg="non-city slugs must not print error noise")
        code, out, _ = self.run_main(["cities"], _router(two, NON_CITY))
        self.assertEqual(code, 0)
        self.assertIn("Auckland", out)

    def test_cities_schema_failures_exit_6(self) -> None:
        cases = [
            ("schema_home_no_city", _page({"className": "Home"}), NON_CITY),
            ("home_missing_props", _nd('{"buildId":"x"}'), NON_CITY),
            ("home_error_html", b"<html><body>502 Bad Gateway</body></html>", NON_CITY),
            ("all_404", HOME, (lambda u: _http_error(u, 404))),
        ]
        for label, home, default in cases:
            with self.subTest(label=label):
                code, out, err = self.run_main(["cities", "--json"], _router({SITE + "/": home}, default))
                self.assertEqual(code, 6, msg=err)
                self.assertEqual(out, "")

    # -- city / __NEXT_DATA__ probe rows ----------------------------------------
    def test_city_next_data_probe_rows(self) -> None:
        body = '{"props":{"pageProps":{"page":{"className":"City","id":1,"title":%s,"slug":"auckland"}}}}'
        ok_cases = [
            ("entities_kept", _nd(body % json.dumps('Tom &quot;Big&quot; &amp; Co')), 'Tom &quot;Big&quot; &amp; Co'),
            ("attrs_reversed", _nd(body % '"A"', 'type="application/json" id="__NEXT_DATA__"'), "A"),
            ("attrs_spaced", _nd(body % '"A"', 'id = "__NEXT_DATA__"  type = "application/json" '), "A"),
            ("extra_attrs", _nd(body % '"A"', 'id="__NEXT_DATA__" type="application/json" crossorigin nonce="abc"'), "A"),
            ("single_quoted", _nd(body % '"A"', "id='__NEXT_DATA__' type='application/json'"), "A"),
            ("no_type", _nd(body % '"A"', 'id="__NEXT_DATA__"'), "A"),
            ("markup_in_string", _nd(body % json.dumps("x </div> <b> y")), "x </div> <b> y"),
            ("decoy_first",
             b'<html><script id="__NEXT_DATA__x" type="application/json">{"props":{}}</script>'
             b'<script type="application/json">{"a":1}</script>' + _nd(body % '"Real"'), "Real"),
        ]
        for label, doc, title in ok_cases:
            with self.subTest(label=label):
                code, out, err = self.run_main(["city", "auckland", "--json"], _router({}, doc))
                self.assertEqual(code, 0, msg=err)
                self.assertEqual(json.loads(out)["title"], title)
        bad_cases = [
            ("nan", _nd('{"props":{"pageProps":{"page":{"className":"City","id":1,"rating":NaN}}}}')),
            ("502_no_next_data", b"<html><body>502 Bad Gateway</body></html>"),
            ("text_javascript", _nd(body % '"A"', 'id="__NEXT_DATA__" type="text/javascript"')),
            ("unclosed_script", b'<html><script id="__NEXT_DATA__" type="application/json">{"props":'),
            ("root_list", _nd("[1,2]")),
            ("props_string", _nd('{"props":"x"}')),
        ]
        for label, doc in bad_cases:
            with self.subTest(label=label):
                code, out, err = self.run_main(["city", "auckland", "--json"], _router({}, doc))
                self.assertEqual(code, 6, msg=err)
                self.assertEqual(out, "")

    # -- availability / search / detail probe rows -----------------------------
    def _avail_gql(self, slots: int = 8):
        def handler(req):
            ids = req["variables"]["restaurantIds"]
            return _gql_json({"data": {"allAvailabilitySearch": [
                {"restaurantId": rid, "available": True, "dataStatus": "LIVE", "syncStatus": "COMPLETE",
                 "availableTimes": [{"date": "2026-12-15", "time": f"18:{i:02d}", "available": True}
                                    for i in range(slots)]}
                for rid in ids]}})
        return handler

    def test_availability_probe_rows(self) -> None:
        for argv in (["12a"], ["-1"], ["0"], [""], ["1", "--limit", "0"], ["1", "--limit", "-2"]):
            with self.subTest(argv=argv):
                code, out, _ = self.run_main(["availability", *argv, "--json"], _router({}, NON_CITY, self._avail_gql()))
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
        for argv, ids in (([" 12 "], [12]), (["12, 34"], [12, 34]), (["1,,2"], [1, 2])):
            with self.subTest(argv=argv):
                code, out, err = self.run_main(["availability", *argv, "--json", "--no-refresh"],
                                               _router({}, NON_CITY, self._avail_gql()))
                self.assertEqual(code, 0, msg=err)
                self.assertEqual([r["restaurant_id"] for r in json.loads(out)["results"]], ids)
        code, out, _ = self.run_main(["availability", "123", "456", "--json", "--limit", "3", "--no-refresh"],
                                     _router({}, NON_CITY, self._avail_gql()))
        self.assertEqual(code, 0)
        self.assertEqual([len(r["slots"]) for r in json.loads(out)["results"]], [3, 3])
        code, out, _ = self.run_main(["availability", "123", "--limit", "3", "--no-refresh"],
                                     _router({}, NON_CITY, self._avail_gql()))
        self.assertEqual(code, 0)
        self.assertEqual(len([ln for ln in out.splitlines() if ln.startswith("  ")]), 3)
        bad_gql = [
            ("html_interstitial", (b"<html>challenge</html>", "text/html")),
            ("null_body", (b"null", "application/json")),
            ("nan", (b'{"data":{"allAvailabilitySearch":[{"restaurantId":1,"x":NaN}]}}', "application/json")),
        ]
        for label, resp in bad_gql:
            with self.subTest(label=label):
                code, out, _ = self.run_main(["availability", "1", "--json", "--no-refresh"],
                                             _router({}, NON_CITY, lambda _req, r=resp: r))
                self.assertEqual(code, 6)
                self.assertEqual(out, "")

    def test_graphql_response_boundary_rows(self) -> None:
        item = {"restaurantId": 1, "available": True, "syncStatus": "COMPLETE", "availableTimes": []}
        bad = [
            ("data_empty_object", {"data": {}}),
            ("no_data_key", {"foo": 1}),
            ("errors_empty_data_null", {"errors": [], "data": None}),
            ("errors_non_empty_no_data", {"errors": [{"message": "x"}]}),
            ("errors_non_empty_with_data", {"errors": [{"message": "x"}], "data": {"allAvailabilitySearch": [item]}}),
            ("errors_not_list", {"errors": "boom", "data": {"allAvailabilitySearch": []}}),
            ("data_is_list", {"data": [1]}),
            ("availability_null", {"data": {"allAvailabilitySearch": None}}),
            ("availability_not_list", {"data": {"allAvailabilitySearch": {"x": 1}}}),
            ("availability_string_item", {"data": {"allAvailabilitySearch": ["x"]}}),
            ("availability_null_item", {"data": {"allAvailabilitySearch": [item, None]}}),
        ]
        for label, body in bad:
            with self.subTest(label=label):
                code, out, err = self.run_main(["availability", "1", "--json", "--no-refresh"],
                                               _router({}, NON_CITY, lambda _req, b=body: _gql_json(b)))
                self.assertEqual(code, 6, msg=err)
                self.assertEqual(out, "")
        good = [
            ("empty_results", {"data": {"allAvailabilitySearch": []}}, [], [1]),
            ("empty_errors_list_with_data", {"errors": [], "data": {"allAvailabilitySearch": [item]}}, [1], []),
        ]
        for label, body, result_ids, no_data in good:
            with self.subTest(label=label):
                code, out, err = self.run_main(["availability", "1", "--json", "--no-refresh"],
                                               _router({}, NON_CITY, lambda _req, b=body: _gql_json(b)))
                self.assertEqual(code, 0, msg=err)
                payload = json.loads(out)
                self.assertEqual([r["restaurant_id"] for r in payload["results"]], result_ids)
                self.assertEqual(payload["no_data_ids"], no_data)

        pages = {SITE + "/auckland": _city(1, "auckland", "Auckland")}
        search_bad = [
            ("ids_missing_key", {"data": {}}),
            ("ids_string_item", {"data": {"allRestaurants": ["x"]}}),
            ("ids_non_int_id", {"data": {"allRestaurants": [{"id": "abc"}]}}),
        ]
        for label, body in search_bad:
            with self.subTest(label=label):
                code, out, err = self.run_main(["search", "--json"],
                                               _router(pages, NON_CITY, lambda _req, b=body: _gql_json(b)))
                self.assertEqual(code, 6, msg=err)
                self.assertEqual(out, "")
        code, out, err = self.run_main(["search", "--json"],
                                       _router(pages, NON_CITY, lambda _req: _gql_json({"data": {"allRestaurants": []}})))
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out)["count"], 0)
        for label, body, expected in (
            ("detail_missing_key", {"data": {}}, 6),
            ("detail_string", {"data": {"Restaurant": "x"}}, 6),
            ("detail_null_not_found", {"data": {"Restaurant": None}}, 1),
        ):
            with self.subTest(label=label):
                code, out, _ = self.run_main(["detail", "5", "--json"],
                                             _router({}, NON_CITY, lambda _req, b=body: _gql_json(b)))
                self.assertEqual(code, expected)
                self.assertEqual(out, "")

    def test_search_and_detail_probe_rows(self) -> None:
        restaurant = {"__typename": "Restaurant", "id": 11, "title": "Thai Palace", "slug": "/auckland/thai-palace",
                      "reviewSummary": "Great thai", "sessionTypes": ["dinner"], "region": {"id": 1, "menuTitle": "Auckland"}}

        def gql(req):
            if "AllRestaurantIds" in req["query"]:
                return _gql_json({"data": {"allRestaurants": [{"id": 11}, {"id": 12}]}})
            rid = req["variables"]["id"]
            return _gql_json({"data": {"Restaurant": {**restaurant, "id": rid, "title": f"Thai {rid}"}}})

        pages = {SITE + "/auckland": _city(1, "auckland", "Auckland")}
        code, out, err = self.run_main(["search", "thai", "--json"], _router(pages, NON_CITY, gql))
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(json.loads(out)["count"], 2)
        code, out, _ = self.run_main(["search", "--limit", "1", "--json"], _router(pages, NON_CITY, gql))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["count"], 1)
        code, out, _ = self.run_main(["detail", "11", "--json"], _router(pages, NON_CITY, gql))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["id"], 11)
        for argv in (["detail", "0"], ["search", "--limit", "0"]):
            with self.subTest(argv=argv):
                code, out, _ = self.run_main(argv, _router(pages, NON_CITY, gql))
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
        # A city page that is rate-limited during search still surfaces exit 4.
        code, _, _ = self.run_main(["search", "thai"], _router({SITE + "/auckland": _rate_limited}, NON_CITY, gql))
        self.assertEqual(code, 4)


if __name__ == "__main__":
    loader = unittest.defaultTestLoader
    suite = unittest.TestSuite([
        loader.loadTestsFromTestCase(FirstTableContractTests),
        loader.loadTestsFromTestCase(FirstTableRegressionTable),
    ])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if not outcome.wasSuccessful():
        raise SystemExit(1)
    raise SystemExit(run_contract_test(SKILL_DIR))
