#!/usr/bin/env python3
"""Deterministic aggregate-finance parser and CLI contract tests."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(SKILL.parents[1] / "lib"))

import cli  # noqa: E402
import nzfetch  # noqa: E402
from election_results import (  # noqa: E402
    parse_document_links,
    parse_overall_results,
    parse_turnout,
    parse_winning_candidates,
)
from political_finance import (  # noqa: E402
    ANNUAL_URL,
    EXPENSE_URLS,
    filter_party,
    parse_annual_aggregates,
    parse_expense_aggregates,
    parse_money,
    parse_reporting_rules,
    safe_source_url,
)

STAMP = "2026-09-12T00:00:00Z"
FIXTURES = SKILL / "tests" / "fixtures"
ANNUAL = (FIXTURES / "finance-annual.html").read_text(encoding="utf-8")
EXPENSES = (FIXTURES / "finance-expenses.html").read_text(encoding="utf-8")


class ParserTests(unittest.TestCase):
    def test_annual_aggregate_grain_and_privacy_boundary(self) -> None:
        rows = parse_annual_aggregates(ANNUAL, ANNUAL_URL, STAMP, 2025)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["party_name_as_published"], "Kōwhai Example Party")
        self.assertEqual(rows[0]["amount_nzd"], "1234.50")
        self.assertEqual(rows[1]["amount_nzd"], "0.00")
        self.assertIsNone(rows[3]["amount_nzd"])
        self.assertEqual(rows[0]["filing_dates"], ["2026-04-30", "2026-05-08"])
        serialised = json.dumps(rows)
        for forbidden in ("Individual contributor", "document_url", "address"):
            self.assertNotIn(forbidden, serialised)

    def test_expense_aggregates_remain_distinct_metrics(self) -> None:
        rows = parse_expense_aggregates(EXPENSES, EXPENSE_URLS[2023], STAMP, 2023)
        self.assertEqual(len(rows), 8)
        self.assertEqual(rows[2]["metric"], "broadcasting_allocation")
        self.assertEqual(rows[2]["amount_nzd"], "0.00")
        self.assertIsNone(rows[-1]["amount_nzd"])
        self.assertTrue(all(row["period_start"] == "2023-07-14" for row in rows))
        self.assertTrue(all(row["period_end"] == "2023-10-13" for row in rows))
        expense_rules = parse_reporting_rules(EXPENSES, EXPENSE_URLS[2023], STAMP, 2023)
        self.assertTrue(any(row["amounts_nzd_mentioned"] == ["1388000.00", "32600.00"] for row in expense_rules))
        self.assertTrue(any(row["rule_type"] == "component_party" for row in expense_rules))
        self.assertTrue(any("13 March, 2024" in str(row["evidence_text"]) and row["rule_type"] == "filing_deadline" for row in expense_rules))
        self.assertTrue(any("need to declare" in str(row["evidence_text"]) for row in expense_rules))
        self.assertTrue(any("required to include an audit report" in str(row["evidence_text"]) for row in expense_rules))
        self.assertTrue(all(row["reporting_year"] == 2023 for row in expense_rules))

    def test_site_alert_banner_does_not_displace_page_election_year(self) -> None:
        # Since the 2026 General Election the Commission prepends a site-wide
        # alert section with a hidden "Alert" h2 ahead of the page h1. It must
        # not unscope the 2023 page rules or become a rule itself.
        banner = (
            '<section id="banner__alert" aria-labelledby="banner-title">'
            '<h2 id="banner-title" hidden>Alert</h2><div id="banner__alert__body"><div class="alert">'
            "<p>Voting in the 2026 General Election closes today! Parties must declare spending over $1,000.</p>"
            "</div></div></section>"
        )
        with_banner = EXPENSES.replace("<body>", "<body>" + banner, 1)
        self.assertNotEqual(with_banner, EXPENSES)
        rules = parse_reporting_rules(with_banner, EXPENSE_URLS[2023], STAMP, 2023)
        self.assertEqual(rules, parse_reporting_rules(EXPENSES, EXPENSE_URLS[2023], STAMP, 2023))
        evidence = "\n".join(str(row["evidence_text"]) for row in rules)
        for required in ("$1,388,000", "$32,600", "13 March, 2024", "need to declare", "required to include an audit report"):
            self.assertIn(required, evidence)
        self.assertNotIn("2026 General Election", evidence)
        self.assertNotIn("Alert", {str(row["heading"]) for row in rules})
        self.assertEqual(
            parse_expense_aggregates(with_banner, EXPENSE_URLS[2023], STAMP, 2023),
            parse_expense_aggregates(EXPENSES, EXPENSE_URLS[2023], STAMP, 2023),
        )
        annual_with_banner = ANNUAL.replace("<body>", "<body>" + banner, 1)
        self.assertEqual(
            parse_reporting_rules(annual_with_banner, ANNUAL_URL, STAMP, 2025),
            parse_reporting_rules(ANNUAL, ANNUAL_URL, STAMP, 2025),
        )

    def test_rule_year_comes_from_reporting_section_not_deadline_year(self) -> None:
        rules_2024 = parse_reporting_rules(ANNUAL, ANNUAL_URL, STAMP, 2024)
        threshold = next(row for row in rules_2024 if row["amounts_nzd_mentioned"] == ["20000.00"])
        self.assertEqual(threshold["reporting_year"], 2024)
        self.assertIn("30 April 2025", str(threshold["evidence_text"]))
        with self.assertRaisesRegex(ValueError, "scoped to 2025"):
            parse_reporting_rules(
                '<h1>Party returns</h1><button class="accordion__title">2024 party returns</button>'
                '<p>Returns were due on 30 April 2025 and include donations over $20,000 during 2024.</p>',
                ANNUAL_URL,
                STAMP,
                2025,
            )

    def test_reporting_rules_retain_wording_without_effective_date_guess(self) -> None:
        rules = parse_reporting_rules(ANNUAL, ANNUAL_URL, STAMP, 2025)
        threshold = next(row for row in rules if row["amounts_nzd_mentioned"])
        self.assertEqual(threshold["reporting_year"], 2025)
        self.assertEqual(threshold["amounts_nzd_mentioned"], ["5000.00"])
        self.assertIsNone(threshold["effective_from"])
        self.assertEqual(threshold["interpretation_status"], "source_wording_only_not_normalised_legal_rule")

    def test_empty_party_filter_is_successful_empty_data(self) -> None:
        rows = parse_annual_aggregates(ANNUAL, ANNUAL_URL, STAMP, 2025)
        self.assertEqual(filter_party(rows, "No Such Synthetic Party"), [])

    def test_adversarial_layout_amount_duplicate_and_url_fail_closed(self) -> None:
        bad_layout = ANNUAL.replace("<td>$1,234.50</td>", '<td colspan="2">$1,234.50</td>', 1)
        with self.assertRaisesRegex(ValueError, "layout"):
            parse_annual_aggregates(bad_layout, ANNUAL_URL, STAMP, 2025)
        bad_amount = ANNUAL.replace("$1,234.50", "about $1,234", 1)
        with self.assertRaisesRegex(ValueError, "amount"):
            parse_annual_aggregates(bad_amount, ANNUAL_URL, STAMP, 2025)
        duplicate = ANNUAL.replace("</table>", "<tr><td>Kōwhai Example Party</td><td>$2</td><td>$3</td><td></td><td></td></tr></table>", 1)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            parse_annual_aggregates(duplicate, ANNUAL_URL, STAMP, 2025)
        expense_row = '<tr><td>Kōwhai Example Party</td><td>$2</td><td>$3</td><td>$4</td><td>$5</td><td>Filed</td></tr>'
        duplicate_expense = EXPENSES.replace("</table>", expense_row + "</table>", 1)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            parse_expense_aggregates(duplicate_expense, EXPENSE_URLS[2023], STAMP, 2023)
        for url in ("http://elections.nz/example", "https://elections.nz.evil.test/", "https://user:secret@elections.nz/"):
            with self.assertRaises(ValueError):
                safe_source_url(url)
        for value in ("$12,34", "1.234", "NaN", "-1", "1e3"):
            with self.assertRaises(ValueError):
                parse_money(value)
        with self.assertRaisesRegex(ValueError, "requested reporting year 2016"):
            parse_annual_aggregates(ANNUAL, ANNUAL_URL, STAMP, 2016)


class CliTests(unittest.TestCase):
    def invoke(self, argv: list[str], response: str | Exception) -> tuple[int, str, str]:
        stdout, stderr = io.StringIO(), io.StringIO()
        side_effect = response if isinstance(response, Exception) else None
        return_value = None if side_effect else response
        with patch.object(sys, "argv", ["cli.py", *argv]), patch.object(
            cli.nzfetch, "fetch_text", return_value=return_value, side_effect=side_effect
        ), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = cli.main()
        return code, stdout.getvalue(), stderr.getvalue()

    def test_cli_normal_and_empty_result_envelopes(self) -> None:
        code, stdout, _ = self.invoke(["finance-aggregates", "Kōwhai", "--year", "2025", "--json"], ANNUAL)
        payload = json.loads(stdout)
        self.assertEqual(code, 0)
        self.assertTrue(payload["ok"])
        self.assertEqual(len(payload["data"]), 2)
        self.assertFalse(payload["blocked"])

        code, stdout, _ = self.invoke(["finance-aggregates", "Missing", "--year", "2025", "--json"], ANNUAL)
        payload = json.loads(stdout)
        self.assertEqual(code, 0)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["data"], [])

    def test_cli_blocked_is_not_empty_success(self) -> None:
        code, stdout, stderr = self.invoke(
            ["finance-aggregates", "--year", "2025", "--json"],
            nzfetch.Blocked("official source challenge"),
        )
        self.assertEqual(code, 4)
        self.assertEqual(stdout, "")
        error = json.loads(stderr)
        self.assertEqual(error["error"], "blocked")
        self.assertNotIn("data", error)

    def test_cli_unsupported_requested_year_layout_is_schema_error(self) -> None:
        code, stdout, stderr = self.invoke(
            ["finance-aggregates", "--year", "2016", "--json"], ANNUAL
        )
        self.assertEqual(code, 6)
        self.assertEqual(stdout, "")
        error = json.loads(stderr)
        self.assertEqual(error["error"], "invalid_input_or_source_schema")
        self.assertIn("requested reporting year 2016", error["message"])

    def test_cli_layout_schema_errors_exit_6_while_usage_errors_exit_2(self) -> None:
        bad_annual = ANNUAL.replace("<td>$1,234.50</td>", '<td colspan="2">$1,234.50</td>', 1)
        code, stdout, stderr = self.invoke(
            ["finance-aggregates", "--kind", "annual", "--year", "2025", "--json"], bad_annual
        )
        self.assertEqual(code, 6)
        self.assertEqual(stdout, "")
        self.assertIn("unsupported annual aggregate row layout", json.loads(stderr)["message"])

        bad_expense = EXPENSES.replace("<td>$100.00</td>", '<td colspan="2">$100.00</td>', 1)
        code, stdout, stderr = self.invoke(
            ["finance-aggregates", "--kind", "expenses", "--year", "2023", "--json"], bad_expense
        )
        self.assertEqual(code, 6)
        self.assertEqual(stdout, "")
        self.assertIn("unsupported party-expense aggregate row layout", json.loads(stderr)["message"])

        for argv in (
            ["finance-aggregates", "--kind", "annual", "--year", "2025", "--limit", "0", "--json"],
            ["finance-aggregates", "--kind", "annual", "--year", "2025", "--limit", "101", "--json"],
            ["finance-aggregates", "--kind", "expenses", "--year", "2020", "--json"],
            ["finance-rules", "--kind", "expenses", "--year", "2020", "--json"],
            ["results", "--year", "2014", "--json"],
            ["results", "--year", "2005", "--json"],
            ["results", "--year", "1999", "--json"],
        ):
            code, stdout, stderr = self.invoke(argv, AssertionError("should not fetch on usage error"))
            self.assertEqual(code, 2, f"expected exit 2 for {argv}, got {code}: {stderr}")
            self.assertEqual(stdout, "")
            self.assertEqual(json.loads(stderr)["error"], "invalid_input_or_source_schema")


class DocumentLinksAndResultsTests(unittest.TestCase):
    OVERALL = (FIXTURES / "overall-results.csv").read_text(encoding="utf-8")
    TURNOUT = (FIXTURES / "turnout.csv").read_text(encoding="utf-8")
    CANDIDATES = (FIXTURES / "winning-candidates.csv").read_text(encoding="utf-8")

    def test_parse_document_links_accepts_elections_and_www_and_nested_markup(self) -> None:
        html = (
            '<section><h3>Example &amp; Co Party</h3>'
            '<section><p>Nested note</p></section>'
            '<a href="/assets/returns/relative.pdf"><span>Standard PDF</span></a> '
            '<a href = "https://www.elections.nz/assets/returns/www-host.pdf"><span><strong>2023</strong> Return &amp; Audit</span></a> '
            "<a data-note='a > b' href = '/assets/returns/spaced.xlsx'><em>Spaced</em> Attr</a> "
            '<a href="https://example.com/external.pdf">Off host</a> '
            '<a href="https://elections.nz.evil.test/spoof.pdf">Spoofed host</a> '
            '<a href="http://elections.nz/insecure.pdf">Insecure</a> '
            '<a href="https://user:pass@elections.nz/creds.pdf">Userinfo</a>'
            '</section>'
            '<li>Example &amp; Co Party<ul><li>2023</li></ul>'
            '<a href="https://elections.nz/assets/returns/nested-li.csv"><span>CSV</span></a></li>'
            '<section><table>'
            '<tr><td>Example &amp; Co Party</td><td><a href="/assets/returns/row-match.pdf"><span>Row Match</span></a></td></tr>'
            '<tr><td>Other Party</td><td><a href="/assets/returns/row-other.pdf">Row Other</a></td></tr>'
            '</table></section>'
            '<section><script>var party = "Example & Co Party";</script>'
            '<a href="/assets/returns/in-script.pdf">Ignored</a></section>'
        )
        rows = parse_document_links(html, "https://elections.nz/finance", STAMP, "Example & Co Party")
        by_url = {str(row["document_url"]): row for row in rows}
        self.assertEqual(
            set(by_url),
            {
                "https://elections.nz/assets/returns/relative.pdf",
                "https://www.elections.nz/assets/returns/www-host.pdf",
                "https://elections.nz/assets/returns/spaced.xlsx",
                "https://elections.nz/assets/returns/nested-li.csv",
                "https://elections.nz/assets/returns/row-match.pdf",
            },
        )
        self.assertEqual(by_url["https://www.elections.nz/assets/returns/www-host.pdf"]["title"], "2023 Return & Audit")
        self.assertEqual(by_url["https://elections.nz/assets/returns/spaced.xlsx"]["title"], "Spaced Attr")
        self.assertEqual(by_url["https://elections.nz/assets/returns/relative.pdf"]["title"], "Standard PDF")

        # Symmetric host acceptance when source_url uses www.elections.nz
        www_html = (
            '<section><h3>Example Party</h3>'
            '<a href="https://elections.nz/assets/returns/bare-host.pdf">Bare host</a> '
            '<a href="/assets/returns/www-relative.pdf">Relative</a></section>'
        )
        www_rows = parse_document_links(www_html, "https://www.elections.nz/finance", STAMP, "Example Party")
        self.assertEqual(
            {str(row["document_url"]) for row in www_rows},
            {
                "https://elections.nz/assets/returns/bare-host.pdf",
                "https://www.elections.nz/assets/returns/www-relative.pdf",
            },
        )

    def test_non_finite_numbers_rejected_as_schema_errors(self) -> None:
        url = "https://archive.electionresults.govt.nz/electionresults_2023/statistics/csv/overall-results-summary.csv"
        for bad in ("NaN", "Inf", "-Inf"):
            with self.assertRaisesRegex(ValueError, "non-finite"):
                parse_overall_results(self.OVERALL.replace("38.08", bad, 1), url, STAMP)
            with self.assertRaisesRegex(ValueError, "non-finite"):
                parse_turnout(self.TURNOUT.replace("80.30", bad, 1), url, STAMP)
            with self.assertRaisesRegex(ValueError, "non-finite"):
                parse_winning_candidates(self.CANDIDATES.replace("48.26%", f"{bad}%", 1), url, STAMP)

        stdout, stderr = io.StringIO(), io.StringIO()
        nan_csv = self.OVERALL.replace("38.08", "NaN", 1)
        with patch.object(sys, "argv", ["cli.py", "results", "--year", "2023", "--limit", "1", "--json"]), patch.object(
            cli.nzfetch, "fetch_text", return_value=nan_csv
        ), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = cli.main()
        self.assertEqual(code, 6)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("non-finite", json.loads(stderr.getvalue())["message"])


class ResultsExportCliTests(unittest.TestCase):
    """Results exports: archive host first, and HTTP 404 is permanent drift, not an outage."""

    OVERALL = (FIXTURES / "overall-results.csv").read_text(encoding="utf-8")
    ARCHIVE = "https://archive.electionresults.govt.nz/electionresults_2023/statistics/csv/overall-results-summary.csv"
    ORIGINAL = "https://electionresults.govt.nz/electionresults_2023/statistics/csv/overall-results-summary.csv"

    def invoke(self, responses: list[str | Exception]) -> tuple[int, str, str, list[str]]:
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["cli.py", "results", "--year", "2023", "--limit", "2", "--json"]), patch.object(
            cli.nzfetch, "fetch_text", side_effect=responses
        ) as fetch, contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = cli.main()
        return code, stdout.getvalue(), stderr.getvalue(), [call.args[0] for call in fetch.call_args_list]

    def test_archive_host_is_the_primary_official_source(self) -> None:
        code, stdout, _, urls = self.invoke([self.OVERALL])
        self.assertEqual(code, 0)
        self.assertEqual(urls, [self.ARCHIVE])
        payload = json.loads(stdout)
        self.assertEqual(payload["source"]["url"], self.ARCHIVE)
        self.assertEqual(payload["data"][0]["source_url"], self.ARCHIVE)
        self.assertEqual(payload["data"][0]["party"], "National Party")

    def test_original_host_is_used_only_when_archive_answers_404(self) -> None:
        code, stdout, _, urls = self.invoke([nzfetch.FetchError(f"HTTP 404 from {self.ARCHIVE}"), self.OVERALL])
        self.assertEqual(code, 0)
        self.assertEqual(urls, [self.ARCHIVE, self.ORIGINAL])
        self.assertEqual(json.loads(stdout)["source"]["url"], self.ORIGINAL)

    def test_404_everywhere_is_export_not_found_not_unavailable(self) -> None:
        code, stdout, stderr, urls = self.invoke([
            nzfetch.FetchError(f"HTTP 404 from {self.ARCHIVE}"),
            nzfetch.FetchError(f"HTTP 404 from {self.ORIGINAL}"),
        ])
        self.assertEqual(code, 6)
        self.assertEqual(stdout, "")
        error = json.loads(stderr)
        self.assertEqual(error["error"], "export_not_found")
        self.assertEqual(error["http_status"], 404)
        self.assertEqual(error["tried_urls"], [self.ARCHIVE, self.ORIGINAL])
        self.assertEqual(urls, [self.ARCHIVE, self.ORIGINAL])
        self.assertNotIn("data", error)

    def test_block_and_transient_errors_keep_their_states_without_host_hopping(self) -> None:
        code, _, stderr, urls = self.invoke([nzfetch.Blocked("official source challenge")])
        self.assertEqual((code, json.loads(stderr)["error"], urls), (4, "blocked", [self.ARCHIVE]))
        code, _, stderr, urls = self.invoke([nzfetch.FetchError(f"HTTP 503 from {self.ARCHIVE}")])
        self.assertEqual((code, json.loads(stderr)["error"], urls), (5, "source_unavailable", [self.ARCHIVE]))


class LinkContextRegressionTests(unittest.TestCase):
    """Hawk r2 #466: a party heading in an outer block governs links in nested rows/items."""

    SOURCE = "https://elections.nz/finance"

    def urls(self, html: str, query: str, source: str | None = None) -> list[str]:
        return [str(row["document_url"]) for row in parse_document_links(html, source or self.SOURCE, STAMP, query)]

    def test_outer_heading_governs_links_in_nested_rows_and_items(self) -> None:
        cases = {
            "section > h3 > table > tr > a (review failing input)": (
                '<section><h3>Green Party</h3><table>'
                '<tr><td>Jane Doe</td><td><a href="/assets/green-1.pdf">PDF</a></td></tr>'
                '<tr><td>John Roe</td><td><a href="/assets/green-2.pdf">PDF</a></td></tr>'
                '</table></section>'
            ),
            "section > h2 > ul > li > a": (
                '<section><h2>Green Party</h2><ul>'
                '<li><a href="/assets/green-1.pdf">2024 return</a></li>'
                '<li><a href="/assets/green-2.pdf">2023 return</a></li></ul></section>'
            ),
            "article > h2 > ul > li > a": (
                '<article><h2>Green Party</h2><ul>'
                '<li><a href="/assets/green-1.pdf">2024 return</a></li>'
                '<li><a href="/assets/green-2.pdf">2023 return</a></li></ul></article>'
            ),
            "li text > ul > li > a": (
                '<ul><li>Green Party<ul>'
                '<li><a href="/assets/green-1.pdf">2024 return</a></li>'
                '<li><a href="/assets/green-2.pdf">2023 return</a></li></ul></li></ul>'
            ),
            "section > div > h3 wrapper > table > tr > a": (
                '<section><div class="hdr"><h3><span>Green</span> Party</h3></div><table><tbody>'
                '<tr><td><a href="/assets/green-1.pdf">PDF</a></td></tr>'
                '<tr><td><a href="/assets/green-2.pdf">PDF</a></td></tr></tbody></table></section>'
            ),
            "h2 > h3 sub-heading > ul > li > a": (
                '<section><h2>Green Party</h2><h3>2024 returns</h3><ul>'
                '<li><a href="/assets/green-1.pdf">Return</a></li>'
                '<li><a href="/assets/green-2.pdf">Audit</a></li></ul></section>'
            ),
            "root h2 > ul > li > a": (
                '<h2>Green Party</h2><ul>'
                '<li><a href="/assets/green-1.pdf">Return</a></li>'
                '<li><a href="/assets/green-2.pdf">Audit</a></li></ul>'
                '<h2>Labour Party</h2><ul><li><a href="/assets/labour-1.pdf">Return</a></li></ul>'
            ),
        }
        expected = ["https://elections.nz/assets/green-1.pdf", "https://elections.nz/assets/green-2.pdf"]
        for name, html in cases.items():
            with self.subTest(name):
                self.assertEqual(self.urls(html, "Green Party"), expected)

    def test_other_party_context_stays_excluded(self) -> None:
        cases = {
            "other party row in a heading-less table": (
                '<section><table>'
                '<tr><td>Green Party</td><td><a href="/assets/green-1.pdf">PDF</a></td></tr>'
                '<tr><td>Labour Party</td><td><a href="/assets/labour-1.pdf">PDF</a></td></tr>'
                '</table></section>'
            ),
            "sibling sections with their own headings and tables": (
                '<section><h3>Green Party</h3><table><tr><td><a href="/assets/green-1.pdf">PDF</a></td></tr></table></section>'
                '<section><h3>Labour Party</h3><table><tr><td><a href="/assets/labour-1.pdf">PDF</a></td></tr></table></section>'
            ),
            "later same-level heading in the same section": (
                '<section><h2>Green Party</h2><ul><li><a href="/assets/green-1.pdf">PDF</a></li></ul>'
                '<h2>Labour Party</h2><ul><li><a href="/assets/labour-1.pdf">PDF</a></li></ul></section>'
            ),
            "nested section with a different heading": (
                '<section><h2>Green Party</h2><ul><li><a href="/assets/green-1.pdf">PDF</a></li></ul>'
                '<section><h3>Labour Party</h3><ul><li><a href="/assets/labour-1.pdf">PDF</a></li></ul></section></section>'
            ),
            "sibling outer list items": (
                '<ul><li>Green Party<ul><li><a href="/assets/green-1.pdf">PDF</a></li></ul></li>'
                '<li>Labour Party<ul><li><a href="/assets/labour-1.pdf">PDF</a></li></ul></li></ul>'
            ),
        }
        for name, html in cases.items():
            with self.subTest(name):
                self.assertEqual(self.urls(html, "Green Party"), ["https://elections.nz/assets/green-1.pdf"])

    def test_year_subheading_does_not_hide_outer_party_document(self) -> None:
        # Recheck fixA #466: the reporting-year heading describes the period, not a party.
        html = (
            '<section><h2>Green Party</h2>'
            '<article><h3>2025 returns</h3>'
            '<ul><li><a href="/assets/green-2025.pdf">PDF</a></li></ul>'
            '</article></section>'
        )
        self.assertEqual(self.urls(html, "Green Party"), ["https://elections.nz/assets/green-2025.pdf"])
        # A nested year heading under a different party stays excluded.
        other = (
            '<section><h2>Labour Party</h2>'
            '<article><h3>2025 returns</h3>'
            '<ul><li><a href="/assets/labour-2025.pdf">PDF</a></li></ul>'
            '</article></section>'
        )
        self.assertEqual(self.urls(other, "Green Party"), [])
        # Explicit party cells under a general year heading: only the matching row.
        table = (
            '<h2>2025 returns</h2><table>'
            '<tr><td>Green Party</td><td><a href="/assets/green.pdf">PDF</a></td></tr>'
            '<tr><td>Labour Party</td><td><a href="/assets/labour.pdf">PDF</a></td></tr></table>'
        )
        self.assertEqual(self.urls(table, "Green Party"), ["https://elections.nz/assets/green.pdf"])

    def test_period_heading_must_not_name_a_party(self) -> None:
        # Recheck7 #466: a year in a heading does not make it a period heading;
        # "New Zealand First 2025" names a different party and disowns its link.
        def sub(heading: str, outer: str = "Green Party") -> str:
            return (
                f'<section><h2>{outer}</h2><article><h3>{heading}</h3>'
                '<ul><li><a href="/assets/x.pdf">PDF</a></li></ul></article></section>'
            )

        doc = ["https://elections.nz/assets/x.pdf"]
        rows = [
            (sub("New Zealand First 2025"), []),
            (sub("Labour Party 2025"), []),
            (sub("NZ First 2025"), []),
            (sub("ACT New Zealand 2023"), []),
            (sub("Te Pāti Māori 2024"), []),
            (sub("The Opportunity Party (TOP) 2023"), []),
            (sub("Independent candidates 2023"), []),
            (sub("Other parties 2025"), []),
            (sub("2025 returns", "Labour Party"), []),
            (sub("2025 returns"), doc),
            (sub("2024–2025 annual returns"), doc),
            (sub("Returns for the 2023 general election"), doc),
            (sub("Year ended 31 December 2024"), doc),
            (sub("Party donations 2025"), doc),
            (sub("Donations received 2024/25"), doc),
            (sub("Annual returns"), doc),
            (sub("Green Party 2025"), doc),
            # Final9: dated period headings with extra wording keep the party's link.
            (sub("2025 returns (PDF)"), doc),
            (sub("Amended returns 2025"), doc),
            (sub("2025 returns – updated"), doc),
            (sub("Returns lodged 2025"), doc),
            (sub("2024 annual return (corrected)"), doc),
            (sub("Election 2023: candidate returns"), doc),
            (sub("Electoral Act 1993 returns 2025"), doc),
        ]
        for html, expected in rows:
            with self.subTest(html):
                self.assertEqual(self.urls(html, "Green Party"), expected)

    def test_heading_context_is_reported(self) -> None:
        rows = parse_document_links(
            '<section><h3>Green Party</h3><table><tr><td>Jane Doe</td><td><a href="/assets/green-1.pdf">PDF</a></td></tr></table></section>',
            self.SOURCE, STAMP, "Green Party",
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "PDF")
        self.assertIn("Green Party", str(rows[0]["context"]))
        self.assertIn("Jane Doe", str(rows[0]["context"]))

    def test_review_link_probe_rows(self) -> None:
        def wrap(anchor: str) -> str:
            return f"<section><h3>Example Party</h3>{anchor}</section>"

        kept = {
            '<a href="/assets/x.pdf">x</a>': "https://elections.nz/assets/x.pdf",
            '<a href="https://www.elections.nz/assets/w.pdf">w</a>': "https://www.elections.nz/assets/w.pdf",
            '<a href="https://elections.nz/assets/b.pdf">b</a>': "https://elections.nz/assets/b.pdf",
            "<a class='btn'  href = '/assets/g2.pdf' >g</a>": "https://elections.nz/assets/g2.pdf",
            '<a data-href="/assets/wrong.pdf" href="/assets/right.pdf">r</a>': "https://elections.nz/assets/right.pdf",
            '<A HREF="/assets/UPPER.PDF">u</A>': "https://elections.nz/assets/UPPER.PDF",
            '<a href="/assets/q.pdf?a=1&amp;b=2">q</a>': "https://elections.nz/assets/q.pdf?a=1&b=2",
            '<a href="/assets/v.pdf?v=2">v</a>': "https://elections.nz/assets/v.pdf?v=2",
        }
        for anchor, url in kept.items():
            with self.subTest(kept=anchor):
                self.assertEqual(self.urls(wrap(anchor), "Example Party"), [url])
        for anchor in (
            '<a href="https://evil.example/x.pdf">x</a>',
            '<a href="//evil.example/x.pdf">x</a>',
            '<a href="https://www.elections.nz.evil.example/x.pdf">x</a>',
            '<a href="javascript:alert(1)//x.pdf">x</a>',
            '<a href="http://elections.nz/assets/x.pdf">x</a>',
        ):
            with self.subTest(dropped=anchor):
                self.assertEqual(self.urls(wrap(anchor), "Example Party"), [])
        rows = parse_document_links(
            wrap('<a href="/assets/g.pdf"><span>Green <strong>2025</strong> donation</span></a>'),
            self.SOURCE, STAMP, "Example Party",
        )
        self.assertEqual([row["title"] for row in rows], ["Green 2025 donation"])
        self.assertEqual(
            self.urls(wrap('<a href="/assets/one.pdf">one <a href="/assets/two.pdf">two'), "Example Party"),
            ["https://elections.nz/assets/one.pdf", "https://elections.nz/assets/two.pdf"],
        )

    def invoke(self, argv: list[str], response: str | Exception) -> tuple[int, str, str]:
        stdout, stderr = io.StringIO(), io.StringIO()
        kwargs = {"side_effect": response} if isinstance(response, Exception) else {"return_value": response}
        with patch.object(sys, "argv", ["cli.py", *argv]), patch.object(
            cli.nzfetch, "fetch_text", **kwargs
        ), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = cli.main()
        return code, stdout.getvalue(), stderr.getvalue()

    def test_cli_donations_with_section_heading_and_nested_rows(self) -> None:
        html = (
            '<section><h3>Green Party</h3><table>'
            '<tr><td>Jane Doe</td><td><a href="/assets/green-1.pdf">PDF</a></td></tr>'
            '<tr><td>John Roe</td><td><a href="/assets/green-2.pdf">PDF</a></td></tr>'
            '</table></section>'
            '<section><h3>Labour Party</h3><table>'
            '<tr><td>Ann Poe</td><td><a href="/assets/labour-1.pdf">PDF</a></td></tr></table></section>'
        )
        code, stdout, _ = self.invoke(["donations", "--party", "Green Party", "--json"], html)
        self.assertEqual(code, 0)
        self.assertEqual(
            [row["document_url"] for row in json.loads(stdout)["data"]],
            ["https://elections.nz/assets/green-1.pdf", "https://elections.nz/assets/green-2.pdf"],
        )

    def test_cli_review_probe_rows_unchanged(self) -> None:
        overall = (FIXTURES / "overall-results.csv").read_text(encoding="utf-8")
        finance = (FIXTURES / "finance.html").read_text(encoding="utf-8")
        for argv, response, count in (
            (["results", "--year", "2023", "--limit", "3", "--json"], overall, 2),
            (["results", "--year", "2017", "--json"], overall, 2),
            (["finance-aggregates", "--kind", "annual", "--year", "2025", "--json"], ANNUAL, 4),
            (["finance-rules", "--kind", "annual", "--year", "2025", "--json"], ANNUAL, 2),
            (["finance-aggregates", "--kind", "expenses", "--year", "2023", "--json"], EXPENSES, 8),
            (["donations", "--party", "Example Party", "--json"], finance, 1),
        ):
            with self.subTest(argv=argv):
                code, stdout, _ = self.invoke(argv, response)
                self.assertEqual(code, 0)
                self.assertEqual(len(json.loads(stdout)["data"]), count)
        for argv in (
            ["results", "--year", "2023", "--json"],
            ["finance-aggregates", "--kind", "annual", "--year", "2025", "--json"],
        ):
            with self.subTest(error_page=argv):
                code, stdout, stderr = self.invoke(argv, "<html><body>Service error</body></html>")
                self.assertEqual((code, stdout), (6, ""))
                self.assertEqual(json.loads(stderr)["error"], "invalid_input_or_source_schema")
            with self.subTest(transport=argv):
                code, _, stderr = self.invoke(argv, nzfetch.FetchError("HTTP 503 from upstream"))
                self.assertEqual((code, json.loads(stderr)["error"]), (5, "source_unavailable"))
                code, _, stderr = self.invoke(argv, nzfetch.Blocked("official source challenge"))
                self.assertEqual((code, json.loads(stderr)["error"]), (4, "blocked"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
