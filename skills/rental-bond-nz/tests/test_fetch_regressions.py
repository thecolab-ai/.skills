#!/usr/bin/env python3
"""Offline regression tests that run the real nzfetch transport.

Only urllib is patched (``urllib.request.urlopen`` and ``OpenerDirector.open``),
so nzfetch's allowlist, HTTP-error and bot-challenge checks all run exactly as
they do against the live site. Nothing here touches the network.
"""
from __future__ import annotations

import contextlib
import email.message
import importlib.util
import io
import json
import os
import sys
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
CLI = SKILL_DIR / "scripts" / "cli.py"
FIXTURES = SKILL_DIR / "tests" / "fixtures"

spec = importlib.util.spec_from_file_location("rental_bond_fetch_regressions", CLI)
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)

HTML = "text/html; charset=utf-8"
JSON = "application/json"
CSV = "text/csv"

MARKET_RENT_HTML = (FIXTURES / "market-rent-results.html").read_text(encoding="utf-8")
DATA_PAGE_HTML = (FIXTURES / "rental-bond-data-page.html").read_text(encoding="utf-8")
CHALLENGE_HTML = (FIXTURES / "challenge-page.html").read_text(encoding="utf-8")
TLA_CSV = (FIXTURES / "tla-bonds.csv").read_text(encoding="utf-8")
NOT_FOUND_HTML = "<!DOCTYPE html><html><head><title>Page not found</title></head><body><h1>Page not found</h1></body></html>"
CKAN_OK = json.dumps(
    {
        "success": True,
        "result": {
            "results": [
                {
                    "id": "abc",
                    "name": "rental-bond-data",
                    "title": "Rental bond data",
                    "resources": [{"id": "r1", "name": "TLA", "format": "CSV", "url": "https://www.tenancy.govt.nz/x.csv"}],
                }
            ]
        },
    }
)
SUGGEST_UNIQUE = json.dumps(
    {"suggestions": [{"value": "Auckland - Avondale", "data": {"city": "Auckland"}},
                     {"value": "Auckland - Avondale Heights", "data": {"city": "Auckland"}}]}
)
SUGGEST_AMBIGUOUS = json.dumps(
    {"suggestions": [{"value": "Auckland - Avondale", "data": {"city": "Auckland"}},
                     {"value": "Christchurch - Avondale", "data": {"city": "Christchurch"}}]}
)
SUGGEST_AUCKLAND = json.dumps(
    {"suggestions": [{"value": "Auckland - Avondale", "data": {"city": "Auckland"}},
                     {"value": "Auckland - Ponsonby", "data": {"city": "Auckland"}}]}
)

MARKET = "/rent-bond-and-bills/market-rent/"
SUGGEST = "/market-rent-api/suggestLocations"
DATA_PAGE = "/about-tenancy-services/data-and-statistics/rental-bond-data/"
TLA = "/assets/Uploads/Tenancy/Rental-bond-data/detailed-monthly-tla-tenancy-december-2026.csv"
CKAN = "/api/3/action/package_search"


class FakeResponse:
    def __init__(self, url: str, body: str, content_type: str):
        self._url = url
        self._buf = io.BytesIO(body.encode("utf-8"))
        self.headers = email.message.Message()
        self.headers["Content-Type"] = content_type

    def geturl(self) -> str:
        return self._url

    def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)

    def close(self) -> None:
        pass


def transport(routes: dict[str, tuple]):
    """routes: path -> (status, body, content_type[, final_url]); unmatched paths 404."""
    seen: list[str] = []

    def _open(req, *args, **kwargs):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        seen.append(url)
        path = urllib.parse.urlparse(url).path
        status, body, ctype, *final = routes.get(path, (404, "not found", "text/plain"))
        if status != 200:
            hdrs = email.message.Message()
            raise urllib.error.HTTPError(url, status, "error", hdrs, io.BytesIO(body.encode()))
        return FakeResponse(final[0] if final else url, body, ctype)

    def _opener_open(self, req, *args, **kwargs):
        return _open(req)

    stack = contextlib.ExitStack()
    stack.enter_context(mock.patch.object(urllib.request, "urlopen", _open))
    stack.enter_context(mock.patch.object(urllib.request.OpenerDirector, "open", _opener_open))
    stack.enter_context(
        mock.patch.dict(os.environ, {"FETCH_PROXY": "", "HTTPS_PROXY": "", "https_proxy": ""})
    )
    return stack, seen


def run_cli(argv: list[str], routes: dict[str, tuple]) -> tuple[int, dict, str]:
    stack, _seen = transport(routes)
    out, err = io.StringIO(), io.StringIO()
    with stack, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    text = out.getvalue().strip()
    payload = json.loads(text) if text else {}
    return code, payload, err.getvalue()


def market(body: str, ctype: str = HTML, status: int = 200) -> dict[str, tuple]:
    return {MARKET: (status, body, ctype)}


class FailingInputTests(unittest.TestCase):
    """The blocking finding: valid HTML pages were classed as bot challenges (exit 4)."""

    def test_market_rent_valid_html_results_page(self):
        code, payload, err = run_cli(
            ["market-rent", "--city", "Auckland", "--suburb", "Avondale", "--bedrooms", "3", "--json"],
            market(MARKET_RENT_HTML),
        )
        self.assertEqual(code, 0, payload or err)
        self.assertEqual(len(payload["records"]), 1)
        row = payload["records"][0]
        self.assertEqual((row["property_type"], row["size"], row["median_rent"]), ("House", "3 bedrooms", 680))

    def test_market_rent_area_resolved_via_suggest_then_html(self):
        routes = market(MARKET_RENT_HTML)
        routes[SUGGEST] = (200, SUGGEST_UNIQUE, JSON)
        code, payload, err = run_cli(["market-rent", "--area", "Avondale", "--json"], routes)
        self.assertEqual(code, 0, payload or err)
        self.assertEqual(payload["area"]["label"], "Auckland - Avondale")
        self.assertEqual(payload["returned"], 5)

    def test_datasets_reads_real_tenancy_html_page(self):
        routes = {DATA_PAGE: (200, DATA_PAGE_HTML, HTML), CKAN: (200, CKAN_OK, JSON)}
        code, payload, err = run_cli(["datasets", "--json"], routes)
        self.assertEqual(code, 0, payload or err)
        self.assertEqual(payload["tenancy_asset_count"], 2)
        self.assertEqual(payload["warnings"], [])
        urls = {row["url"] for row in payload["tenancy_asset_datasets"]}
        self.assertIn("https://www.tenancy.govt.nz" + TLA, urls)


class PassingProbeTests(unittest.TestCase):
    """Probe rows from the review where the head already behaved as expected."""

    def test_bonds_all_rows(self):
        code, payload, _ = run_cli(["bonds", "--json"], {TLA: (200, TLA_CSV, CSV)})
        self.assertEqual(code, 0)
        self.assertEqual(payload["returned"], 2)
        self.assertTrue(all(r["location"] == "ALL" for r in payload["records"]))

    def test_bonds_area_and_month_window(self):
        code, payload, _ = run_cli(
            ["bonds", "--area", "Auckland", "--from", "2026-01", "--to", "2026-01", "--json"],
            {TLA: (200, TLA_CSV, CSV)},
        )
        self.assertEqual(code, 0)
        self.assertEqual(payload["returned"], 1)
        self.assertEqual(payload["records"][0]["active_bonds"], 150000)

    def test_areas_two_char_query_succeeds(self):
        code, payload, _ = run_cli(["areas", "--query", "Au", "--json"], {SUGGEST: (200, SUGGEST_AUCKLAND, JSON)})
        self.assertEqual(code, 0)
        self.assertEqual(payload["count"], 2)

    def test_areas_valid_json(self):
        code, payload, _ = run_cli(["areas", "--query", "Auckland", "--json"], {SUGGEST: (200, SUGGEST_AUCKLAND, JSON)})
        self.assertEqual(code, 0)
        self.assertEqual(payload["count"], 2)

    def test_market_rent_ambiguous_area_is_invalid_input(self):
        code, payload, _ = run_cli(
            ["market-rent", "--area", "Avondale", "--json"], {SUGGEST: (200, SUGGEST_AMBIGUOUS, JSON)}
        )
        self.assertEqual(code, 2)
        self.assertEqual(payload["error"], "invalid_input")

    def test_market_rent_filters(self):
        base = ["market-rent", "--city", "Auckland", "--suburb", "Avondale", "--json"]
        code, payload, _ = run_cli(base + ["--property-type", "apartment"], market(MARKET_RENT_HTML))
        self.assertEqual(code, 0)
        self.assertEqual([(r["property_type"], r["median_rent"]) for r in payload["records"]], [("Apartment", 450)])
        code, payload, _ = run_cli(base + ["--bedrooms", "2"], market(MARKET_RENT_HTML))
        self.assertEqual(code, 0)
        self.assertEqual([(r["property_type"], r["size"], r["median_rent"]) for r in payload["records"]],
                         [("House", "2 bedrooms", 560)])
        code, payload, _ = run_cli(base + ["--period", "2026-05"], market(MARKET_RENT_HTML))
        self.assertEqual(code, 0)
        self.assertEqual(payload["returned"], 5)

    def test_market_rent_bedrooms_3_plus(self):
        code, payload, _ = run_cli(
            ["market-rent", "--city", "Auckland", "--suburb", "Avondale", "--bedrooms", "3+", "--json"],
            market(MARKET_RENT_HTML),
        )
        self.assertEqual(code, 0)
        self.assertEqual([r["size"] for r in payload["records"]], ["3 bedrooms", "3+ bedrooms", "4 bedrooms"])

    def test_market_rent_bad_bedrooms_no_traceback(self):
        for as_json in (True, False):
            argv = ["market-rent", "--area", "Auckland - Avondale", "--bedrooms", "three"] + (["--json"] if as_json else [])
            code, payload, err = run_cli(argv, {})
            self.assertEqual(code, 2)
            self.assertNotIn("Traceback", err)
            if as_json:
                self.assertEqual(payload["error"], "invalid_input")

    def test_market_rent_http_404_is_schema_failure(self):
        code, payload, _ = run_cli(
            ["market-rent", "--city", "Auckland", "--suburb", "Avondale", "--json"], market("gone", status=404)
        )
        self.assertEqual(code, 6)
        self.assertEqual(payload["error"], "schema_failure")

    def test_market_rent_html_without_table_fails_closed(self):
        code, payload, _ = run_cli(
            ["market-rent", "--city", "Auckland", "--suburb", "Avondale", "--json"], market(NOT_FOUND_HTML)
        )
        self.assertIn(code, (4, 5, 6))
        self.assertEqual(code, 6)  # well-formed HTML without the table is schema drift
        self.assertIn("table markup not found", payload["message"])

    def test_market_rent_period_heading_without_table_fails_closed(self):
        # Re-check #424: period heading preserved but the whole <table> missing.
        start = MARKET_RENT_HTML.index("<table>")
        end = MARKET_RENT_HTML.index("</table>") + len("</table>")
        page = MARKET_RENT_HTML[:start] + MARKET_RENT_HTML[end:]
        self.assertIn('class="search_details"', page)
        code, payload, _ = run_cli(
            ["market-rent", "--city", "Auckland", "--suburb", "Avondale", "--json"], market(page)
        )
        self.assertEqual(code, 6)
        self.assertIn("table markup not found", payload["message"])

    # Recheck-7 #424: zero rows is only a success inside the real results structure
    # (marketrent-table container + period heading + a <table> with td.head_type).
    def _without_table(self):
        start = MARKET_RENT_HTML.index("<table>")
        end = MARKET_RENT_HTML.index("</table>") + len("</table>")
        return MARKET_RENT_HTML[:start] + MARKET_RENT_HTML[end:]

    @staticmethod
    def _inside_container(page, html):
        return page.replace("</div>\n</main>", html + "\n</div>\n</main>")

    def _area_run(self, page):
        return run_cli(
            ["market-rent", "--area", "Auckland - Avondale", "--property-type", "house", "--json"], market(page)
        )

    def test_market_rent_layout_or_commented_table_fails_closed(self):
        empty_section = (
            '<table>\n<tr><td class="head_type"><h5>House</h5></td></tr>\n'
            "<tr><th>Size</th><th>Active bonds</th><th>Lower quartile</th><th>Median</th><th>Upper quartile</th></tr>\n</table>"
        )
        for extra in (
            '<table role="presentation"><tr><td>Search unavailable</td></tr></table>',  # exact repro
            "<!-- <table><tr><td>Loading</td></tr></table> -->",  # exact repro
            '<table class="layout"><tr><td>No data available</td></tr></table>',  # own
            "<!-- " + empty_section + " -->",  # own: results section only inside a comment
        ):
            code, payload, _ = self._area_run(self._inside_container(self._without_table(), extra))
            self.assertEqual(code, 6, extra)
            self.assertIn("table markup not found", payload["message"])

    def test_market_rent_real_structure_variants(self):
        empty_section = (
            '<table>\n<tr><td class="head_type"><h5>House</h5></td></tr>\n'
            "<tr><th>Size</th><th>Active bonds</th><th>Lower quartile</th><th>Median</th><th>Upper quartile</th></tr>\n</table>"
        )
        # Own: the real results structure with a House section and no data rows is a true empty result.
        code, payload, _ = self._area_run(self._inside_container(self._without_table(), empty_section))
        self.assertEqual(code, 0)
        self.assertEqual(payload["records"], [])
        # Own: a trailing layout table does not disturb the real rows.
        code, payload, _ = self._area_run(
            self._inside_container(MARKET_RENT_HTML, '<table role="presentation"><tr><td>x</td></tr></table>')
        )
        self.assertEqual((code, len(payload["records"])), (0, 4))
        # Own: a commented-out data row is not returned.
        page = MARKET_RENT_HTML.replace("<tr><td>4 bedrooms</td>", "<!-- <tr><td>4 bedrooms</td>").replace(
            "<td>$950</td></tr>", "<td>$950</td></tr> -->"
        )
        code, payload, _ = self._area_run(page)
        self.assertEqual(code, 0)
        self.assertEqual(sorted(r["size"] for r in payload["records"]), ["2 bedrooms", "3 bedrooms", "3+ bedrooms"])

    def test_market_rent_challenge_is_blocked(self):
        code, payload, _ = run_cli(
            ["market-rent", "--city", "Auckland", "--suburb", "Avondale", "--json"], market(CHALLENGE_HTML)
        )
        self.assertEqual(code, 4)
        self.assertEqual(payload["error"], "blocked")

    def test_market_rent_json_without_table(self):
        code, _, _ = run_cli(
            ["market-rent", "--city", "Auckland", "--suburb", "Avondale", "--json"], market('{"Finder":"x"}', JSON)
        )
        self.assertEqual(code, 6)

    def test_market_rent_nan_cell(self):
        page = MARKET_RENT_HTML.replace("<td>$680</td>", "<td>NaN</td>")
        code, payload, _ = run_cli(
            ["market-rent", "--city", "Auckland", "--suburb", "Avondale", "--json"], market(page)
        )
        self.assertEqual(code, 6)
        self.assertIn("non-finite", payload["message"])

    def test_areas_404_and_html(self):
        code, _, _ = run_cli(["areas", "--query", "Auckland", "--json"], {SUGGEST: (404, "x", "text/plain")})
        self.assertEqual(code, 6)
        code, _, _ = run_cli(["areas", "--query", "Auckland", "--json"], {SUGGEST: (200, NOT_FOUND_HTML, HTML)})
        self.assertEqual(code, 4)

    def test_areas_bad_suggestion_shapes(self):
        for body in ('{"suggestions":"oops"}', '{"foo":[]}'):
            code, _, _ = run_cli(["areas", "--query", "Auckland", "--json"], {SUGGEST: (200, body, JSON)})
            self.assertEqual(code, 6, body)

    def test_bonds_404_html_challenge(self):
        code, _, _ = run_cli(["bonds", "--json"], {TLA: (404, "x", "text/plain")})
        self.assertEqual(code, 6)
        code, _, _ = run_cli(["bonds", "--json"], {TLA: (200, NOT_FOUND_HTML, HTML)})
        self.assertEqual(code, 4)
        code, _, _ = run_cli(["bonds", "--json"], {TLA: (200, CHALLENGE_HTML, HTML)})
        self.assertEqual(code, 4)

    def test_bonds_non_finite_median(self):
        for bad in ("NaN", "inf"):
            csv_text = TLA_CSV.replace(",620,", f",{bad},", 1)
            code, _, _ = run_cli(["bonds", "--json"], {TLA: (200, csv_text, CSV)})
            self.assertEqual(code, 6, bad)

    def test_redirect_off_allowlist_is_transport_error(self):
        evil = "https://evil.invalid/x"
        code, _, _ = run_cli(["bonds", "--json"], {TLA: (200, TLA_CSV, CSV, evil)})
        self.assertEqual(code, 5)
        code, _, _ = run_cli(["areas", "--query", "Auckland", "--json"], {SUGGEST: (200, SUGGEST_AUCKLAND, JSON, evil)})
        self.assertEqual(code, 5)

    def test_datasets_ckan_fallback_when_tenancy_fails(self):
        for tenancy in ((200, CHALLENGE_HTML, HTML), (404, "x", "text/plain")):
            code, payload, _ = run_cli(["datasets", "--json"], {DATA_PAGE: tenancy, CKAN: (200, CKAN_OK, JSON)})
            self.assertEqual(code, 0)
            self.assertEqual(payload["ckan_count"], 1)
            self.assertTrue(payload["warnings"])

    def test_datasets_both_failing_is_blocked(self):
        code, payload, _ = run_cli(
            ["datasets", "--json"], {DATA_PAGE: (200, CHALLENGE_HTML, HTML), CKAN: (404, "x", "text/plain")}
        )
        self.assertEqual(code, 4)
        self.assertEqual(payload["error"], "blocked")


class NearbyValidInputTests(unittest.TestCase):
    """Nearby valid inputs: HTML pages pass, real challenges still block."""

    def test_market_rent_html_with_plain_content_type(self):
        code, payload, _ = run_cli(
            ["market-rent", "--area", "Auckland - Avondale", "--property-type", "house", "--json"],
            market(MARKET_RENT_HTML, "text/html"),
        )
        self.assertEqual(code, 0)
        self.assertEqual(payload["returned"], 4)

    def test_areas_json_mislabelled_as_html(self):
        code, payload, _ = run_cli(["areas", "--query", "Auckland", "--json"], {SUGGEST: (200, SUGGEST_AUCKLAND, HTML)})
        self.assertEqual(code, 0)
        self.assertEqual(payload["count"], 2)

    def test_datasets_query_filter_on_html_page(self):
        code, payload, _ = run_cli(
            ["datasets", "--query", "region", "--json"], {DATA_PAGE: (200, DATA_PAGE_HTML, HTML), CKAN: (200, CKAN_OK, JSON)}
        )
        self.assertEqual(code, 0)
        self.assertEqual(payload["tenancy_asset_count"], 1)
        self.assertIn("region", payload["tenancy_asset_datasets"][0]["url"])

    def test_cloudflare_marker_page_still_blocked_for_data_page(self):
        page = "<html><head><title>Attention Required!</title></head><body>cf-chl-bypass</body></html>"
        code, payload, _ = run_cli(
            ["datasets", "--json"], {DATA_PAGE: (200, page, HTML), CKAN: (200, CKAN_OK, JSON)}
        )
        self.assertEqual(code, 0)
        self.assertEqual(payload["tenancy_asset_count"], 0)
        self.assertTrue(any("blocked" in w for w in payload["warnings"]))


def run() -> int:
    loader = unittest.defaultTestLoader
    suite = unittest.TestSuite(
        loader.loadTestsFromTestCase(case)
        for case in (FailingInputTests, PassingProbeTests, NearbyValidInputTests)
    )
    result = unittest.TextTestRunner(stream=sys.stderr, verbosity=1).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(run())
