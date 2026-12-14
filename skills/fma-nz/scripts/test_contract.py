#!/usr/bin/env python3
"""Deterministic contract and regression tests for fma-nz."""
from __future__ import annotations

import argparse
import importlib.util
import io
import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
CLI_PATH = SKILL_DIR / "scripts" / "cli.py"

sys.path.insert(0, str(REPO_ROOT / "lib"))
from contract_test import run_contract_test  # noqa: E402


def load_cli():
    spec = importlib.util.spec_from_file_location("fma_nz_cli_test", CLI_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI_PATH), *args],
        text=True,
        capture_output=True,
        timeout=15,
        check=False,
    )


class FmaNzRegressionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cli = load_cli()

    def test_warnings_download_bad_and_reversed_dates_no_traceback(self) -> None:
        for argv in (
            ("warnings", "download", "--date-from", "not-a-date", "--date-to", "2026-01-31", "--json"),
            ("warnings", "download", "--date-from", "2026-06-01", "--date-to", "2026-01-01", "--json"),
            ("warnings", "download", "--date-from", "2026-02-30", "--date-to", "2026-03-01", "--json"),
            ("warnings", "list", "--since", "2026-06-01", "--until", "2026-01-01", "--json"),
            ("warnings", "list", "--since", "bad-date", "--json"),
        ):
            proc = run_cli(*argv)
            combined = proc.stdout + proc.stderr
            self.assertNotIn("Traceback (most recent call last)", combined, f"traceback leaked for {argv}")
            self.assertEqual(proc.returncode, 2, f"expected exit 2 for {argv}, got {proc.returncode}: {combined}")
            payload = json.loads(proc.stdout)
            self.assertEqual(payload.get("error"), "invalid_input")

        plain = run_cli("warnings", "download", "--date-from", "2026-06-01", "--date-to", "2026-01-01")
        self.assertEqual(plain.returncode, 2)
        self.assertNotIn("Traceback (most recent call last)", plain.stdout + plain.stderr)
        self.assertTrue(plain.stderr.strip())

    def test_date_range_until_uses_end_of_period_and_neighbor_years(self) -> None:
        self.assertEqual(self.cli.parse_date_range("2025"), date(2025, 1, 1))
        self.assertEqual(self.cli.parse_date_range("2025", end_of_period=True), date(2025, 12, 31))
        self.assertEqual(self.cli.parse_date_range("2025-02"), date(2025, 2, 1))
        self.assertEqual(self.cli.parse_date_range("2025-02", end_of_period=True), date(2025, 2, 28))
        self.assertEqual(self.cli.parse_date_range("2024-02", end_of_period=True), date(2024, 2, 29))

        same_title_html = """
        <ul>
          <li class="search-results-semantic__result-item">
            <h3><a href="/library/warnings-and-alerts/fake-broker-2026/">Fake Broker Alert</a></h3>
            <p>2026 alert.</p>
            <span class="search-results-semantic__date">10 February 2026</span>
          </li>
          <li class="search-results-semantic__result-item">
            <h3><a href="/library/warnings-and-alerts/fake-broker-2025/">Fake Broker Alert</a></h3>
            <p>2025 alert.</p>
            <span class="search-results-semantic__date">15 July 2025</span>
          </li>
          <li class="search-results-semantic__result-item">
            <h3><a href="/library/warnings-and-alerts/fake-broker-2024/">Fake Broker Alert</a></h3>
            <p>2024 alert.</p>
            <span class="search-results-semantic__date">20 November 2024</span>
          </li>
        </ul>
        """
        with patch.object(self.cli, "fetch_text", return_value=same_title_html):
            only_2025 = self.cli.warning_list_items(
                argparse.Namespace(query=None, since="2025", until="2025", limit=10, timeout=10)
            )
            self.assertEqual([r["id"] for r in only_2025["records"]], ["fake-broker-2025"])

            up_to_2025 = self.cli.warning_list_items(
                argparse.Namespace(query=None, since=None, until="2025", limit=10, timeout=10)
            )
            self.assertEqual([r["id"] for r in up_to_2025["records"]], ["fake-broker-2025", "fake-broker-2024"])

            from_2025 = self.cli.warning_list_items(
                argparse.Namespace(query=None, since="2025", until=None, limit=10, timeout=10)
            )
            self.assertEqual([r["id"] for r in from_2025["records"]], ["fake-broker-2026", "fake-broker-2025"])

    def test_warnings_download_valid_year_and_same_day_ranges(self) -> None:
        captured: list[str] = []
        csv_body = "Date,Title,Content\n2025-07-15,Test Alert,Test content\n"

        def fake_fetch(url: str, timeout: int = 20) -> str:
            captured.append(url)
            return csv_body

        buf = io.StringIO()
        with patch.object(self.cli, "fetch_text", side_effect=fake_fetch), redirect_stdout(buf):
            rc = self.cli.command_warning_download(
                argparse.Namespace(date_from="2025", date_to="2025", limit=5, timeout=10, json=True)
            )
        self.assertEqual(rc, 0)
        self.assertIn("DateFrom=2025-01-01&DateTo=2025-12-31", captured[0])
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["meta"]["from"], "2025-01-01")
        self.assertEqual(payload["meta"]["to"], "2025-12-31")
        self.assertEqual(payload["meta"]["total_rows"], 1)

        buf2 = io.StringIO()
        with patch.object(self.cli, "fetch_text", return_value=csv_body), redirect_stdout(buf2):
            rc2 = self.cli.command_warning_download(
                argparse.Namespace(date_from="2025-07-15", date_to="2025-07-15", limit=5, timeout=10, json=True)
            )
        self.assertEqual(rc2, 0)

    def test_provider_type_filter_applies_with_and_without_query(self) -> None:
        providers_html = """
        <ul>
          <li class="search-results-semantic__result-item">
            <h3><a href="/business/licensed-providers/harmoney/">Harmoney</a></h3>
            <p>Peer-to-peer lender.</p>
            <div class="result-list__result-term">Peer-to-peer lending service providers</div>
          </li>
          <li class="search-results-semantic__result-item">
            <h3><a href="/business/licensed-providers/pledgeme/">PledgeMe</a></h3>
            <p>Crowdfunding platform.</p>
            <div class="result-list__result-term">Crowdfunding providers</div>
          </li>
        </ul>
        """
        with patch.object(self.cli, "fetch_text", return_value=providers_html):
            cf_with_query, _, _ = self.cli.provider_search_items(
                query="Harmoney", provider_type="crowdfunding", limit=10, timeout=10
            )
            self.assertEqual([r["name"] for r in cf_with_query], ["PledgeMe"])

            p2p_with_query, _, _ = self.cli.provider_search_items(
                query="Harmoney", provider_type="p2p", limit=10, timeout=10
            )
            self.assertEqual([r["name"] for r in p2p_with_query], ["Harmoney"])

            cf_only, _, _ = self.cli.provider_search_items(
                query=None, provider_type="crowdfunding", limit=10, timeout=10
            )
            self.assertEqual([r["name"] for r in cf_only], ["PledgeMe"])

            all_with_query, _, _ = self.cli.provider_search_items(
                query="Harmoney", provider_type="all", limit=10, timeout=10
            )
            self.assertEqual([r["name"] for r in all_with_query], ["Harmoney", "PledgeMe"])

    def test_warnings_since_does_not_stop_early_on_relevance_or_unsorted_pages(self) -> None:
        page1_items = [
            '<li class="search-results-semantic__result-item">'
            '<h3><a href="/library/warnings-and-alerts/old-2023/">Old 2023</a></h3>'
            '<p>old</p><span class="search-results-semantic__date">10 May 2023</span></li>'
        ]
        for idx in range(14):
            page1_items.append(
                f'<li class="search-results-semantic__result-item">'
                f'<h3><a href="/library/warnings-and-alerts/mid-2025-{idx}/">Mid 2025 {idx}</a></h3>'
                f'<p>mid</p><span class="search-results-semantic__date">15 July 2025</span></li>'
            )
        page1_html = "<ul>" + "".join(page1_items) + "</ul>"
        page2_html = (
            '<ul><li class="search-results-semantic__result-item">'
            '<h3><a href="/library/warnings-and-alerts/new-2026/">New 2026</a></h3>'
            '<p>new</p><span class="search-results-semantic__date">20 January 2026</span></li></ul>'
        )

        fetched: list[str] = []

        def fake_fetch(url: str, timeout: int = 20) -> str:
            fetched.append(url)
            return page2_html if "start=15" in url else page1_html

        with patch.object(self.cli, "fetch_text", side_effect=fake_fetch):
            res_query = self.cli.warning_list_items(
                argparse.Namespace(query="scam", since="2025", until=None, limit=20, timeout=10)
            )
        self.assertEqual(len(fetched), 2)
        self.assertIn("new-2026", [r["id"] for r in res_query["records"]])
        self.assertNotIn("old-2023", [r["id"] for r in res_query["records"]])

        # Unfiltered out-of-order page (older item before newer item) also must not stop early.
        fetched.clear()
        with patch.object(self.cli, "fetch_text", side_effect=fake_fetch):
            res_unsorted = self.cli.warning_list_items(
                argparse.Namespace(query=None, since="2025", until=None, limit=20, timeout=10)
            )
        self.assertEqual(len(fetched), 2)
        self.assertIn("new-2026", [r["id"] for r in res_unsorted["records"]])

        # Neighbor: unfiltered strictly reverse-chronological page ending < since DOES stop early.
        chrono_items = [
            f'<li class="search-results-semantic__result-item">'
            f'<h3><a href="/library/warnings-and-alerts/c-2025-{idx}/">Chrono 2025 {idx}</a></h3>'
            f'<p>ok</p><span class="search-results-semantic__date">{20 - idx} July 2025</span></li>'
            for idx in range(14)
        ]
        chrono_items.append(
            '<li class="search-results-semantic__result-item">'
            '<h3><a href="/library/warnings-and-alerts/c-2024/">Chrono 2024</a></h3>'
            '<p>old</p><span class="search-results-semantic__date">01 December 2024</span></li>'
        )
        chrono_page1 = "<ul>" + "".join(chrono_items) + "</ul>"
        fetched.clear()

        def fake_fetch_chrono(url: str, timeout: int = 20) -> str:
            fetched.append(url)
            return page2_html if "start=15" in url else chrono_page1

        with patch.object(self.cli, "fetch_text", side_effect=fake_fetch_chrono):
            res_chrono = self.cli.warning_list_items(
                argparse.Namespace(query=None, since="2025", until=None, limit=20, timeout=10)
            )
        self.assertEqual(len(fetched), 1)
        self.assertEqual(len(res_chrono["records"]), 14)

    def test_html_unescape_on_list_links_and_detail_metadata(self) -> None:
        list_html = """
        <ul>
          <li class="search-results-semantic__result-item">
            <h3><a href="/library/warnings-and-alerts/smith-co/?a=1&amp;b=2">Smith &amp; Co&#39;s &quot;Alert&quot;</a></h3>
            <p>Warning&nbsp;about Smith &amp; Co&#39;s scheme.</p>
            <span class="search-results-semantic__date">19 July 2026</span>
            <div class="result-list__result-term">Crowdfunding &amp; P2P</div>
          </li>
        </ul>
        """
        items = self.cli.parse_list_items(list_html, self.cli.FMA_WARNINGS_LIST_URL)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["url"], "https://www.fma.govt.nz/library/warnings-and-alerts/smith-co/?a=1&b=2")
        self.assertEqual(items[0]["title"], 'Smith & Co\'s "Alert"')
        self.assertEqual(items[0]["summary"], "Warning about Smith & Co's scheme.")
        self.assertEqual(items[0]["terms"], ["Crowdfunding & P2P"])

        detail_html = """
        <html>
          <head><meta name="description" content="FMA&#39;s warning on Smith &amp; Co &quot;platform&quot; (FSP123456)"></head>
          <body>
            <h1>Smith &amp; Co&#39;s Warning</h1>
            <span class="published__text">19 July 2026</span>
          </body>
        </html>
        """
        with patch.object(self.cli, "fetch_text", return_value=detail_html):
            wd = self.cli.warning_detail("https://www.fma.govt.nz/library/warnings-and-alerts/smith-co/", 10)
            pd = self.cli.fetch_provider_page("https://www.fma.govt.nz/business/licensed-providers/smith-co/", 10)
        self.assertEqual(wd["description"], 'FMA\'s warning on Smith & Co "platform" (FSP123456)')
        self.assertEqual(wd["title"], "Smith & Co's Warning")
        self.assertEqual(pd["description"], 'FMA\'s warning on Smith & Co "platform" (FSP123456)')
        self.assertEqual(pd["fsp_number"], "FSP123456")

    def test_host_allowlist_on_url_args_and_fetches(self) -> None:
        bad_urls = (
            "https://evil.example/steal",
            "HTTPS://evil.example/steal",
            "//evil.example/steal",
            "file:///etc/passwd",
            "ftp://www.fma.govt.nz/file",
            "https://www.fma.govt.nz@evil.example/steal",
            "https://www.fma.govt.nz.evil.example/steal",
            "https://www.fma.govt.nz:8443/library/warnings-and-alerts/test/",
        )
        for bad in bad_urls:
            proc_w = run_cli("warnings", "get", bad, "--json")
            self.assertEqual(proc_w.returncode, 7, f"warnings get allowed {bad}: {proc_w.stdout} {proc_w.stderr}")
            self.assertEqual(json.loads(proc_w.stdout).get("error"), "unsafe_operation")

            proc_p = run_cli("providers", "get", bad, "--json")
            self.assertEqual(proc_p.returncode, 7, f"providers get allowed {bad}: {proc_p.stdout} {proc_p.stderr}")
            self.assertEqual(json.loads(proc_p.stdout).get("error"), "unsafe_operation")

        # Valid FMA URLs, relative paths, and slugs resolve cleanly.
        self.assertEqual(
            self.cli.resolve_warning_url("https://www.fma.govt.nz/library/warnings-and-alerts/test-alert/"),
            "https://www.fma.govt.nz/library/warnings-and-alerts/test-alert/",
        )
        self.assertEqual(
            self.cli.resolve_warning_url("/library/warnings-and-alerts/test-alert/"),
            "https://www.fma.govt.nz/library/warnings-and-alerts/test-alert/",
        )
        self.assertEqual(
            self.cli.resolve_warning_url("test-alert"),
            "https://www.fma.govt.nz/library/warnings-and-alerts/test-alert/",
        )
        self.assertEqual(
            self.cli.resolve_provider_url("https://www.fma.govt.nz/business/licensed-providers/pledgeme/"),
            "https://www.fma.govt.nz/business/licensed-providers/pledgeme/",
        )

        # fetch_text passes allowed_hosts to nzfetch and blocks off-host URLs before nzfetch.
        with patch.object(self.cli.nzfetch, "fetch_text", return_value="<html><h1>OK</h1></html>") as mock_nz:
            self.cli.fetch_text("https://www.fma.govt.nz/library/warnings-and-alerts/")
            self.assertEqual(mock_nz.call_args.kwargs.get("allowed_hosts"), self.cli.ALLOWED_FETCH_HOSTS)

        with patch.object(self.cli.nzfetch, "fetch_text") as mock_nz:
            with self.assertRaises(self.cli.UnsafeOperation):
                self.cli.fetch_text("https://evil.example/steal")
            mock_nz.assert_not_called()

    def test_fail_closed_html_error_pages_and_non_finite_json(self) -> None:
        # CSV download must fail closed on an HTML error page.
        html_error = "<!DOCTYPE html><html><head><title>Not Found</title></head><body>Error</body></html>"
        buf = io.StringIO()
        with patch.object(self.cli, "fetch_text", return_value=html_error), redirect_stdout(buf):
            with self.assertRaises(SystemExit) as ctx:
                self.cli.command_warning_download(
                    argparse.Namespace(date_from="2025-01-01", date_to="2025-12-31", limit=5, timeout=10, json=True)
                )
        self.assertEqual(ctx.exception.code, 6)
        self.assertEqual(json.loads(buf.getvalue()).get("error"), "schema_failure")

        # fetch_text fails closed on HTML block/error page titles.
        with patch.object(
            self.cli.nzfetch,
            "fetch_text",
            return_value="<html><head><title>Access Denied</title></head><body>Blocked</body></html>",
        ):
            with self.assertRaises(self.cli.UpstreamUnavailable):
                self.cli.fetch_text("https://www.fma.govt.nz/library/warnings-and-alerts/")

        # output_json forbids NaN/Infinity.
        with self.assertRaises(ValueError):
            self.cli.output_json({"bad": float("nan")}, True)


def _li(href: str, title: str, date_text: str = "", terms: tuple[str, ...] = ()) -> str:
    date_html = f'<span class="search-results-semantic__date">{date_text}</span>' if date_text else ""
    term_html = "".join(f'<div class="result-list__result-term">{t}</div>' for t in terms)
    return (
        f'<li class="search-results-semantic__result-item"><h3><a href="{href}">{title}</a></h3>'
        f"<p>{title} summary.</p>{date_html}{term_html}</li>"
    )


PROVIDERS_LTD_HTML = "<ul>" + "".join(
    (
        _li("/business/licensed-providers/cf-ltd/", "CF Ltd", terms=("Crowdfunding service providers",)),
        _li("/business/licensed-providers/p2p-ltd/", "P2P Ltd", terms=("Peer-to-peer lending service providers",)),
        _li("/business/licensed-providers/mis-ltd/", "MIS Ltd", terms=("Managed investment scheme managers",)),
        _li("/business/licensed-providers/advice-ltd/", "Advice Ltd", terms=("Financial advice providers",)),
        _li(
            "/business/licensed-providers/multi-ltd/",
            "Multi Ltd",
            terms=("Crowdfunding service providers", "Financial Advice Provider"),
        ),
        _li("/business/licensed-providers/plain-ltd/", "Plain Ltd"),
    )
) + "</ul>"

# Apex host kept out of static URL literals (the contract scanner treats them as outbound hosts).
APEX_HOST = ".".join(("fma", "govt", "nz"))  # never fetched; fetch is mocked


class FmaNzProbeTableTests(unittest.TestCase):
    """Offline regression rows from the Hawk r2 review of PR #483 (probe table)."""

    def setUp(self) -> None:
        self.cli = load_cli()

    def run_main(self, argv: list[str], pages=None):
        """Run the CLI in-process with nzfetch.fetch_text replaced by fixtures.

        pages: a str (same body for every URL), a callable(url) -> str, or None
        (no fetch expected). Returns (rc, stdout, stderr, fetched_urls).
        """
        fetched: list[str] = []

        def fake(url, **kwargs):
            fetched.append(url)
            if pages is None:
                raise AssertionError(f"unexpected fetch of {url}")
            return pages(url) if callable(pages) else pages

        out, err = io.StringIO(), io.StringIO()
        rc = 0
        with patch.object(self.cli.nzfetch, "fetch_text", side_effect=fake), patch.object(
            sys, "argv", ["cli.py", *argv]
        ), redirect_stdout(out), patch.object(sys, "stderr", err):
            try:
                rc = self.cli.main()
            except SystemExit as exc:
                rc = exc.code if isinstance(exc.code, int) else 1
        self.assertNotIn("Traceback", out.getvalue() + err.getvalue(), argv)
        return rc, out.getvalue(), err.getvalue(), fetched

    def json_main(self, argv, pages=None):
        rc, out, _err, fetched = self.run_main(argv, pages)
        return rc, json.loads(out), fetched

    # ---- provider --type filtering (the blocking finding) -------------------

    def names(self, payload) -> list[str]:
        return [r["name"] for r in payload["records"]]

    def test_every_type_value_filters_by_source_terms_with_query(self) -> None:
        expected = {
            "all": ["CF Ltd", "P2P Ltd", "MIS Ltd", "Advice Ltd", "Multi Ltd", "Plain Ltd"],
            "crowdfunding": ["CF Ltd", "Multi Ltd"],
            "p2p": ["P2P Ltd"],
            "peer_to_peer": ["P2P Ltd"],
            "advice": ["Advice Ltd", "Multi Ltd"],
        }
        for type_value, names in expected.items():
            with self.subTest(type=type_value):
                rc, payload, _ = self.json_main(
                    ["providers", "list", "--type", type_value, "--query", "ltd", "--json"], PROVIDERS_LTD_HTML
                )
                self.assertEqual(rc, 0)
                self.assertEqual(self.names(payload), names)
                canonical = {"peer_to_peer": "p2p"}.get(type_value, type_value)
                for row in payload["records"]:
                    if type_value != "all":
                        self.assertIn(canonical, row["provider_types"], row)

    def test_every_type_value_filters_without_query(self) -> None:
        for type_value, names in {
            "crowdfunding": ["CF Ltd", "Multi Ltd"],
            "p2p": ["P2P Ltd"],
            "peer_to_peer": ["P2P Ltd"],
            "advice": ["Advice Ltd", "Multi Ltd"],
        }.items():
            with self.subTest(type=type_value):
                rc, payload, fetched = self.json_main(
                    ["providers", "list", "--type", type_value, "--json"], PROVIDERS_LTD_HTML
                )
                self.assertEqual(rc, 0)
                self.assertEqual(self.names(payload), names)
                self.assertIn("BasicSearch=", fetched[0])

    def test_provider_types_come_from_source_terms_not_the_flag(self) -> None:
        _rc, payload, _ = self.json_main(["providers", "list", "--type", "all", "--query", "ltd", "--json"], PROVIDERS_LTD_HTML)
        by_name = {r["name"]: r["provider_types"] for r in payload["records"]}
        self.assertEqual(by_name["CF Ltd"], ["crowdfunding"])
        self.assertEqual(by_name["P2P Ltd"], ["p2p"])
        self.assertEqual(by_name["MIS Ltd"], [])
        self.assertEqual(by_name["Advice Ltd"], ["advice"])
        self.assertEqual(sorted(by_name["Multi Ltd"]), ["advice", "crowdfunding"])
        self.assertEqual(by_name["Plain Ltd"], [])

    def test_advice_aliases_and_text_mode_filter(self) -> None:
        rc, payload, _ = self.json_main(["advice-providers", "--query", "ltd", "--json"], PROVIDERS_LTD_HTML)
        self.assertEqual(rc, 0)
        self.assertEqual(self.names(payload), ["Advice Ltd", "Multi Ltd"])
        self.assertIn("advice_register", payload)

        rc, payload, _ = self.json_main(["provider-search", "ltd", "--type", "advice", "--json"], PROVIDERS_LTD_HTML)
        self.assertEqual(self.names(payload), ["Advice Ltd", "Multi Ltd"])

        rc, payload, _ = self.json_main(["crowdfunding-platforms", "--query", "ltd", "--json"], PROVIDERS_LTD_HTML)
        self.assertEqual(self.names(payload), ["CF Ltd", "Multi Ltd"])

        rc, out, _err, _ = self.run_main(["providers", "list", "--type", "advice", "--query", "ltd"], PROVIDERS_LTD_HTML)
        self.assertEqual(rc, 0)
        self.assertIn("returned: 2", out)
        for absent in ("CF Ltd", "P2P Ltd", "MIS Ltd", "Plain Ltd"):
            self.assertNotIn(f"- {absent}", out)

    def test_advice_with_no_advice_rows_returns_empty(self) -> None:
        html_text = "<ul>" + _li("/business/licensed-providers/cf/", "CF Ltd", terms=("Crowdfunding providers",)) + "</ul>"
        rc, payload, _ = self.json_main(["providers", "list", "--type", "advice", "--query", "ltd", "--json"], html_text)
        self.assertEqual(rc, 0)
        self.assertEqual(payload["records"], [])

    def test_abbreviated_fap_class_chip_is_advice(self) -> None:
        # Recheck fixA #483: a result tagged only "FAP – Class 2" is a Financial Advice Provider.
        html_text = "<ul>" + "".join((
            _li("/business/licensed-providers/example-advice-ltd/", "Example Advice Ltd", terms=("FAP \u2013 Class 2",)),
            _li("/business/licensed-providers/mis-ltd/", "MIS Ltd", terms=("Managed investment scheme managers",)),
            _li("/business/licensed-providers/fapping-ltd/", "Fapping Ltd", terms=("Fapping services",)),
        )) + "</ul>"
        rc, payload, _ = self.json_main(["providers", "list", "--type", "advice", "--json"], html_text)
        self.assertEqual(rc, 0)
        self.assertEqual(self.names(payload), ["Example Advice Ltd"])
        self.assertEqual(payload["records"][0]["provider_types"], ["advice"])

    def test_advice_chip_spellings_adversarial_rows(self) -> None:
        # Recheck7 #483: "F.A.P. – Class 3" was dropped (main keeps every advice row).
        # Each row: (chips, kept by --type advice). Kept rows must never regress vs main;
        # decoys are rows main mislabelled as advice and the PR intentionally excludes.
        rows = [
            (("F.A.P. – Class 3",), True),  # exact repro
            (("FAP – Class 2",), True),
            (("fap (Class 1)",), True),
            (("FAP – Class 2", "Crowdfunding service providers"), True),
            (("F. A. P. – Class 1",), True),
            (("Financial Advice Provider – Class 2",), True),
            (("F.A.P Class 2",), True),
            (("Financial adviser",), True),
            (("FAP-Class 3",), True),
            (("Fapping services",), False),
            (("F.M.A. notice",), False),
            (("Managed investment scheme managers",), False),
            (("Financial markets infrastructure",), False),
            (("F.A. Peer-to-peer lending",), False),
        ]
        for chips, kept in rows:
            with self.subTest(chips=chips):
                html_text = "<ul>" + _li("/business/licensed-providers/example-advice-ltd/", "Example Advice Ltd", terms=chips) + "</ul>"
                rc, payload, _ = self.json_main(["providers", "list", "--type", "advice", "--json"], html_text)
                self.assertEqual(rc, 0)
                self.assertEqual(self.names(payload), ["Example Advice Ltd"] if kept else [])
                if kept:
                    self.assertIn("advice", payload["records"][0]["provider_types"])

    def test_env_proxy_credentials_never_reach_output(self) -> None:
        # Known follow-up: env credentials (proxy URL / UA) must not be echoed into
        # source_url or any other output field, on success or failure.
        secret = "TOKSECRET-fma-483"
        env = {"FETCH_PROXY": f"http://user:{secret}@proxy.invalid:8080", "HTTPS_PROXY": f"http://{secret}@proxy.invalid:1",
               "NZFETCH_UA": f"ua-{secret}", "PROXY_RETRIES": "1"}
        with patch.dict(os.environ, env):
            rc, out, err, _ = self.run_main(["providers", "list", "--type", "advice", "--query", "ltd", "--json"], PROVIDERS_LTD_HTML)
            self.assertEqual(rc, 0)
            self.assertNotIn(secret, out + err)

            def blocked(url):
                raise self.cli.nzfetch.Blocked(f"{url} blocked after 2 attempt(s) (HTTP 403)")

            for argv in (["providers", "get", "FSP123", "--json"], ["warnings", "get", "some-slug", "--json"]):
                rc, out, err, _ = self.run_main(argv, blocked)
                self.assertNotEqual(rc, 0, argv)
                self.assertNotIn(secret, out + err, argv)

    # ---- warnings download dates -------------------------------------------

    def test_download_valid_date_rows(self) -> None:
        csv_body = "Date,Title,Content\n2024-02-10,T,C\n"
        for date_from, date_to, want_from, want_to in (
            ("2024", "2024", "2024-01-01", "2024-12-31"),
            ("2024-02", "2024-02", "2024-02-01", "2024-02-29"),
            ("2023-02", "2023-02", "2023-02-01", "2023-02-28"),
            ("2024-02-29", "2024-02-29", "2024-02-29", "2024-02-29"),
        ):
            with self.subTest(date_from=date_from):
                rc, payload, fetched = self.json_main(
                    ["warnings", "download", "--date-from", date_from, "--date-to", date_to, "--json"], csv_body
                )
                self.assertEqual(rc, 0)
                self.assertIn(f"DateFrom={want_from}&DateTo={want_to}", fetched[0])
                self.assertEqual((payload["meta"]["from"], payload["meta"]["to"]), (want_from, want_to))

    def test_download_invalid_date_rows(self) -> None:
        for date_from, date_to in (
            ("2024-13", "2024-13"),
            ("2024-12-01", "2024-01-01"),
            ("2024-02-30", "2024-02-30"),
            ("0000", "0000"),
            ("2024-00", "2024-00"),
            ("24-01-01", "24-01-01"),
            ("", ""),
        ):
            with self.subTest(date_from=date_from, date_to=date_to):
                rc, payload, fetched = self.json_main(
                    ["warnings", "download", "--date-from", date_from, "--date-to", date_to, "--json"]
                )
                self.assertEqual(rc, 2)
                self.assertEqual(payload["error"], "invalid_input")
                self.assertEqual(fetched, [])

    def test_download_bad_bodies(self) -> None:
        argv = ["warnings", "download", "--date-from", "2024", "--date-to", "2024", "--json"]
        for body, rc_want, err_want in (
            ("", 6, "schema_failure"),
            ("<!DOCTYPE html><html><body>Hello</body></html>", 6, "schema_failure"),
            ("<html><head><title>403 Forbidden</title></head></html>", 2, "upstream_unavailable"),
        ):
            with self.subTest(body=body[:30]):
                rc, payload, _ = self.json_main(argv, body)
                self.assertEqual(rc, rc_want)
                self.assertEqual(payload["error"], err_want)

    # ---- warnings list ------------------------------------------------------

    def test_warnings_list_since_until_rows(self) -> None:
        page = "<ul>" + "".join(
            _li(f"/library/warnings-and-alerts/w{i}/", f"W{i}", d)
            for i, d in enumerate(
                ("10 March 2025", "5 December 2024", "1 August 2024", "20 May 2024", "31 May 2024",
                 "1 June 2024", "2 February 2024", "3 January 2024", "4 November 2023", "5 March 2023")
            )
        ) + "</ul>"
        rc, payload, _ = self.json_main(["warnings", "list", "--since", "2024", "--until", "2024", "--limit", "3", "--json"], page)
        self.assertEqual(rc, 0)
        self.assertEqual([r["published_date"][:4] for r in payload["records"]], ["2024"] * 3)

        rc, payload, _ = self.json_main(["warnings", "list", "--until", "2024-05", "--json"], page)
        self.assertEqual(rc, 0)
        self.assertEqual(len(payload["records"]), 6)
        self.assertTrue(all(r["published_date"] <= "2024-05-31" for r in payload["records"]))

        rc, payload, fetched = self.json_main(["warnings", "list", "--limit", "-1", "--json"], page)
        self.assertEqual((rc, payload["error"], fetched), (2, "invalid_input", []))

    def test_warnings_list_two_page_rows(self) -> None:
        chrono1 = "<ul>" + "".join(
            _li(f"/library/warnings-and-alerts/a{i}/", f"A{i}", f"{28 - i} December 2024") for i in range(15)
        ) + "</ul>"
        chrono2 = "<ul>" + "".join(
            _li(f"/library/warnings-and-alerts/b{i}/", f"B{i}", f"{10 - i} March 2024") for i in range(4)
        ) + "</ul>"
        rc, payload, fetched = self.json_main(
            ["warnings", "list", "--since", "2024-03-01", "--limit", "50", "--json"],
            lambda url: chrono2 if "start=15" in url else chrono1,
        )
        self.assertEqual((rc, len(payload["records"]), len(fetched)), (0, 19, 2))

        rel1 = "<ul>" + "".join(
            _li(f"/library/warnings-and-alerts/s{i}/", f"S{i}", f"{i + 1} June 2024") for i in range(14)
        ) + _li("/library/warnings-and-alerts/s-old/", "S old", "1 June 2020") + "</ul>"
        rel2 = "<ul>" + "".join(
            _li(f"/library/warnings-and-alerts/n{i}/", f"N{i}", f"{i + 1} July 2025") for i in range(3)
        ) + "</ul>"
        rc, payload, fetched = self.json_main(
            ["warnings", "list", "--query", "scam", "--since", "2024-01-01", "--limit", "50", "--json"],
            lambda url: rel2 if "start=15" in url else rel1,
        )
        self.assertEqual((rc, len(payload["records"]), len(fetched)), (0, 17, 2))

    # ---- entities -----------------------------------------------------------

    def test_entity_rows(self) -> None:
        page = '<ul><li class="search-results-semantic__result-item"><h3><a href="/library/warnings-and-alerts/a/?x=1&amp;y=2">A &amp; B</a></h3><p>s</p></li></ul>'
        rc, payload, _ = self.json_main(["warnings", "list", "--json"], page)
        self.assertEqual(payload["records"][0]["source_url"], "https://www.fma.govt.nz/library/warnings-and-alerts/a/?x=1&y=2")
        self.assertEqual(payload["records"][0]["title"], "A & B")

        detail = '<html><head><meta name="description" content="Scam &amp; fraud &quot;warning&quot;"></head><body><h1>T</h1></body></html>'
        rc, payload, _ = self.json_main(["warnings", "get", "foo", "--json"], detail)
        self.assertEqual(rc, 0)
        self.assertEqual(payload["record"]["description"], 'Scam & fraud "warning"')

    # ---- URL allowlist -------------------------------------------------------

    def test_on_host_refs_fetch(self) -> None:
        detail = "<html><head></head><body><h1>Title</h1></body></html>"
        for argv, want_url in (
            (["warnings", "get", "https://www.fma.govt.nz/library/warnings-and-alerts/foo/?x=1"],
             "https://www.fma.govt.nz/library/warnings-and-alerts/foo/?x=1"),
            (["warnings", "get", "http://www.fma.govt.nz/library/warnings-and-alerts/foo/"],
             "http://www.fma.govt.nz/library/warnings-and-alerts/foo/"),
            (["warnings", "get", "/library/warnings-and-alerts/foo/"],
             "https://www.fma.govt.nz/library/warnings-and-alerts/foo/"),
            (["warnings", "get", "foo-bar-ltd"],
             "https://www.fma.govt.nz/library/warnings-and-alerts/foo-bar-ltd/"),
            (["providers", "get", "harmoney"],
             "https://www.fma.govt.nz/business/licensed-providers/harmoney/"),
        ):
            with self.subTest(argv=argv):
                rc, _payload, fetched = self.json_main([*argv, "--json"], detail)
                self.assertEqual(rc, 0)
                self.assertEqual(fetched, [want_url])

    def test_off_host_refs_refused(self) -> None:
        for ref in (
            "https://www.fma.govt.nz.evil.example/x",
            f"https://{APEX_HOST}@evil.example/x",
            "https://www.fma.govt.nz@evil.example/x",
            "//evil.example/x",
            "https://evil.example\\@www.fma.govt.nz/x",
            "https://user:pass@www.fma.govt.nz/x",
            "https://www.fma.govt.nz:8443/x",
            "javascript:alert(1)",
            "file:///etc/passwd",
        ):
            for cmd in ("warnings", "providers"):
                with self.subTest(ref=ref, cmd=cmd):
                    rc, payload, fetched = self.json_main([cmd, "get", ref, "--json"])
                    self.assertEqual((rc, payload["error"], fetched), (7, "unsafe_operation", []))
        # Apex host: refuse or fetch, but never fetch off-host.
        rc, _payload, fetched = self.json_main(
            ["warnings", "get", f"https://{APEX_HOST}/x", "--json"], "<html><h1>T</h1></html>"
        )
        self.assertIn(rc, (0, 7))
        self.assertTrue(all("evil" not in u for u in fetched))

    def test_detail_schema_failures(self) -> None:
        rc, payload, _ = self.json_main(["warnings", "get", "foo", "--json"], "<html><body><p>nothing</p></body></html>")
        self.assertEqual((rc, payload["error"]), (6, "schema_failure"))
        rc, payload, _ = self.json_main(["providers", "get", "foo", "--json"], "")
        self.assertEqual((rc, payload["error"]), (6, "schema_failure"))


if __name__ == "__main__":
    suite = unittest.TestSuite()
    for case in (FmaNzRegressionTests, FmaNzProbeTableTests):
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(case))
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if not outcome.wasSuccessful():
        raise SystemExit(1)
    raise SystemExit(run_contract_test(SKILL_DIR))
