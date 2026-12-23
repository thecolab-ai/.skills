#!/usr/bin/env python3
"""Deterministic repository and regression contract tests for comcom-connectivity-map."""
from __future__ import annotations

import ast
import importlib.util
import io
import json
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
CLI_PATH = SKILL_DIR / "scripts" / "cli.py"
SMOKE_PATH = SKILL_DIR / "scripts" / "smoke_test.py"

sys.path.insert(0, str(REPO_ROOT / "lib"))
from contract_test import run_contract_test  # noqa: E402


def load_cli():
    spec = importlib.util.spec_from_file_location("comcom_connectivity_map_cli", CLI_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


def make_xlsx(
    *,
    target: str = "worksheets/sheet1.xml",
    sheet_member: str = "xl/worksheets/sheet1.xml",
    rows_xml: str | None = None,
    shared_strings: list[str] | None = None,
    include_sheet_entry: bool = True,
    include_rel_entry: bool = True,
    workbook_xml: str | None = None,
) -> bytes:
    if rows_xml is None:
        if shared_strings is not None:
            rows_xml = (
                '<row r="1">'
                '<c r="A1" t="s"><v>0</v></c>'
                '<c r="B1" t="s"><v>1</v></c>'
                "</row>"
                '<row r="2">'
                '<c r="A2" t="s"><v>2</v></c>'
                '<c r="B2" t="s"><v>3</v></c>'
                "</row>"
                '<row r="3">'
                '<c r="A3" t="inlineStr"><is><t>Rural Net</t></is></c>'
                '<c r="B3" t="inlineStr"><is><t>Fibre</t></is></c>'
                "</row>"
            )
        else:
            rows_xml = (
                '<row r="1">'
                '<c r="A1" t="inlineStr"><is><t>Provider</t></is></c>'
                '<c r="B1" t="inlineStr"><is><t>Technology</t></is></c>'
                "</row>"
                '<row r="2">'
                '<c r="A2" t="inlineStr"><is><t>Acme Telco</t></is></c>'
                '<c r="B2" t="inlineStr"><is><t>Fixed Wireless</t></is></c>'
                "</row>"
            )

    sheets_tag = '<sheet name="Providers" sheetId="1" r:id="rId1"/>' if include_sheet_entry else ""
    rel_tag = (
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        f'Target="{target}"/>'
        if include_rel_entry
        else ""
    )

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        zf.writestr(
            "xl/workbook.xml",
            workbook_xml
            if workbook_xml is not None
            else (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                f"<sheets>{sheets_tag}</sheets></workbook>"
            ),
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f"{rel_tag}</Relationships>",
        )
        if shared_strings is not None:
            si_xml = "".join(f"<si><t>{item}</t></si>" for item in shared_strings)
            zf.writestr(
                "xl/sharedStrings.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f"{si_xml}</sst>",
            )
        if sheet_member:
            zf.writestr(
                sheet_member,
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f"<sheetData>{rows_xml}</sheetData></worksheet>",
            )
    return out.getvalue()


class ComComConnectivityContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cli = load_cli()
        self.provider_url = "https://www.comcom.govt.nz/assets/Provider-List-Updated-26-August-2025.xlsx"
        self.sample_meta = {
            "status": "ok",
            "source_url": self.cli.CONNECTIVITY_URL,
            "fetch_method": "direct_http",
            "coverage_date": "2025-06-30",
            "map_data_year": 2025,
            "current_map_only": True,
            "map": {"embed_url": "https://comcom.emtel.co.nz/publicWebsite/"},
            "provider_list": {
                "label": "Provider List - Updated 26 August 2025",
                "url": self.provider_url,
                "format": "xlsx",
                "updated": "2025-08-26",
                "fetch_method": "direct_http",
            },
            "methodology": {"provider_supplied": True},
            "layers": [],
        }

    def run_cli_main(self, argv: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
            rc = self.cli.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_providers_exits_nonzero_on_dead_link_404(self) -> None:
        err = self.cli.SkillError(
            f"HTTP 404 from {self.provider_url}: Not Found",
            code="dead_link",
            source_url=self.provider_url,
        )
        with mock.patch.object(self.cli, "connectivity_metadata", return_value=self.sample_meta), \
             mock.patch.object(self.cli, "fetch_bytes", side_effect=err):
            rc, stdout, stderr = self.run_cli_main(["providers", "--year", "2025", "--json"])
        self.assertEqual(rc, 5)
        self.assertEqual(stdout.strip(), "")
        payload = json.loads(stderr)
        self.assertEqual(payload["status"], "dead_link")
        self.assertEqual(payload["error"], "dead_link")
        self.assertEqual(payload["source_url"], self.provider_url)

    def test_providers_exits_4_on_blocked_by_upstream(self) -> None:
        err = self.cli.SkillError(
            f"HTTP 403 from {self.provider_url}; public source appears bot-blocked.",
            code="blocked_by_upstream",
            source_url=self.provider_url,
        )
        with mock.patch.object(self.cli, "connectivity_metadata", return_value=self.sample_meta), \
             mock.patch.object(self.cli, "fetch_bytes", side_effect=err):
            rc, stdout, stderr = self.run_cli_main(["providers", "--year", "2025", "--json"])
        self.assertEqual(rc, 4)
        self.assertEqual(stdout.strip(), "")
        self.assertEqual(json.loads(stderr)["status"], "blocked_by_upstream")

    def test_providers_exits_4_on_http_200_bot_challenge_html(self) -> None:
        challenge = b"<!doctype html><html><body>Request unsuccessful. Incapsula incident ID</body></html>"
        with mock.patch.object(self.cli, "connectivity_metadata", return_value=self.sample_meta), \
             mock.patch.object(self.cli, "fetch_bytes", return_value=(challenge, self.provider_url, "text/html")):
            rc, stdout, stderr = self.run_cli_main(["providers", "--year", "2025", "--json"])
        self.assertEqual(rc, 4)
        self.assertEqual(stdout.strip(), "")
        self.assertEqual(json.loads(stderr)["status"], "blocked_by_upstream")

    def test_providers_exits_6_on_bad_zip_parse_error_and_key_error(self) -> None:
        bad_xml = make_xlsx(workbook_xml="<workbook><broken")
        missing_workbook = io.BytesIO()
        with zipfile.ZipFile(missing_workbook, "w") as zf:
            zf.writestr("readme.txt", "not an xlsx")
        missing_sheet_member = make_xlsx(target="worksheets/sheet1.xml", sheet_member="")
        no_sheet_entry = make_xlsx(include_sheet_entry=False)
        no_rel_entry = make_xlsx(include_rel_entry=False)
        empty_sheet = make_xlsx(rows_xml="")

        cases = [
            ("bad_zip", b"<html>not a zip file</html>"),
            ("xml_parse_error", bad_xml),
            ("missing_workbook_key_error", missing_workbook.getvalue()),
            ("missing_sheet_member_key_error", missing_sheet_member),
            ("no_sheet_entry", no_sheet_entry),
            ("no_rel_entry", no_rel_entry),
            ("empty_sheet", empty_sheet),
        ]
        for label, body in cases:
            with self.subTest(case=label):
                with mock.patch.object(self.cli, "connectivity_metadata", return_value=self.sample_meta), \
                     mock.patch.object(
                         self.cli,
                         "fetch_bytes",
                         return_value=(body, self.provider_url, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
                     ):
                    rc, stdout, stderr = self.run_cli_main(["providers", "--year", "2025", "--json"])
                self.assertEqual(rc, 6, f"{label}: expected exit 6, got {rc} (stderr={stderr!r})")
                self.assertEqual(stdout.strip(), "")
                payload = json.loads(stderr)
                self.assertEqual(payload["status"], "schema_error")

    def test_first_worksheet_rows_resolves_relative_and_root_relative_targets(self) -> None:
        cases = [
            ("relative", "worksheets/sheet1.xml", "xl/worksheets/sheet1.xml"),
            ("dot_relative", "./worksheets/sheet1.xml", "xl/worksheets/sheet1.xml"),
            ("parent_relative", "../worksheets/sheet1.xml", "worksheets/sheet1.xml"),
            ("root_relative", "/xl/worksheets/sheet1.xml", "xl/worksheets/sheet1.xml"),
            ("xl_prefixed", "xl/worksheets/sheet1.xml", "xl/worksheets/sheet1.xml"),
        ]
        for label, target, member in cases:
            with self.subTest(target=label):
                xlsx = make_xlsx(target=target, sheet_member=member)
                rows = self.cli.first_worksheet_rows(xlsx)
                self.assertEqual(rows, [{"Provider": "Acme Telco", "Technology": "Fixed Wireless"}])

    def test_providers_succeeds_with_valid_root_relative_xlsx_and_shared_strings(self) -> None:
        xlsx = make_xlsx(
            target="/xl/worksheets/sheet1.xml",
            sheet_member="xl/worksheets/sheet1.xml",
            shared_strings=["Provider", "Technology", "Acme Telco", "Fixed Wireless"],
        )
        with mock.patch.object(self.cli, "connectivity_metadata", return_value=self.sample_meta), \
             mock.patch.object(
                 self.cli,
                 "fetch_bytes",
                 return_value=(xlsx, self.provider_url, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
             ):
            rc, stdout, stderr = self.run_cli_main(["providers", "--year", "2025", "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(stderr, "")
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["count"], 2)
        self.assertEqual(
            payload["providers"],
            [
                {"Provider": "Acme Telco", "Technology": "Fixed Wireless"},
                {"Provider": "Rural Net", "Technology": "Fibre"},
            ],
        )

    def test_providers_unsupported_year_reports_year_not_available(self) -> None:
        with mock.patch.object(self.cli, "connectivity_metadata", return_value=self.sample_meta):
            rc, stdout, stderr = self.run_cli_main(["providers", "--year", "1900", "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(stderr, "")
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "year_not_available")
        self.assertFalse(payload["year_supported_for_map"])

    def test_date_from_text_handles_invalid_calendar_dates_and_valid_dates(self) -> None:
        for invalid in (
            "31 February 2025",
            "Provider-List-Updated-31-February-2025.xlsx",
            "29 February 2025",
            "00 June 2025",
            "31 April 2025",
            "2025-02-31",
        ):
            with self.subTest(invalid=invalid):
                self.assertIsNone(self.cli.date_from_text(invalid))

        self.assertEqual(self.cli.date_from_text("26 August 2025"), "2025-08-26")
        self.assertEqual(self.cli.date_from_text("Provider-List-Updated-26-August-2025.xlsx"), "2025-08-26")
        self.assertEqual(self.cli.date_from_text("29 February 2024"), "2024-02-29")
        self.assertEqual(self.cli.date_from_text("31 February 2025 - updated 30 June 2025"), "2025-06-30")
        self.assertIsNone(self.cli.parse_coverage_date("<p>all the data is as at 31 February 2025.</p>"))

    def test_emit_rejects_non_finite_numbers(self) -> None:
        for bad_value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(bad_value=bad_value):
                with self.assertRaises(self.cli.SkillError) as ctx:
                    self.cli.emit({"value": bad_value}, True)
                self.assertEqual(ctx.exception.code, "schema_error")

    def test_smoke_test_does_not_hardcode_2025_in_live_checks(self) -> None:
        source = SMOKE_PATH.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(SMOKE_PATH))
        fixture_ranges: list[tuple[int, int]] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "test_fixture_parsing":
                fixture_ranges.append((node.lineno, node.end_lineno or node.lineno))

        def in_fixture(lineno: int) -> bool:
            return any(start <= lineno <= end for start, end in fixture_ranges)

        hardcoded: list[tuple[int, object]] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and node.value in (2025, "2025"):
                if not in_fixture(node.lineno):
                    hardcoded.append((node.lineno, node.value))
        self.assertEqual(hardcoded, [], f"smoke_test.py hardcodes 2025 outside fixture test: {hardcoded}")


def make_book(sheets: dict[str, list[list[str]]]) -> bytes:
    """Several named sheets of inline strings; blank cells are left out, as in the real files."""
    out = io.BytesIO()
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    with zipfile.ZipFile(out, "w") as zf:
        tags = "".join(f'<sheet name="{n}" sheetId="{i}" r:id="r{i}"/>' for i, n in enumerate(sheets, 1))
        zf.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>{tags}</sheets></workbook>')
        zf.writestr("xl/styles.xml", f'<styleSheet xmlns="{main}"><numFmts><numFmt numFmtId="170" formatCode="0.0%"/></numFmts>'
                    '<cellXfs><xf numFmtId="0"/><xf numFmtId="9"/><xf numFmtId="170"/></cellXfs></styleSheet>')
        rels = "".join(f'<Relationship Id="r{i}" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1))
        zf.writestr("xl/_rels/workbook.xml.rels", f"<Relationships>{rels}</Relationships>")
        for i, rows in enumerate(sheets.values(), 1):
            xml = ""
            for r, row in enumerate(rows, 1):
                cells = "".join(
                    f'<c r="{chr(65 + c)}{r}" s="{2 if v[-1] == "~" else 1}"><v>{v[:-1]}</v></c>' if v[-1] in "%~"  # 0.6% is 0.6 shown as 60%
                    else f'<c r="{chr(65 + c)}{r}" t="inlineStr"><is><t>{v}</t></is></c>' for c, v in enumerate(row) if v
                )
                xml += f'<row r="{r}">{cells}</row>'
            zf.writestr(f"xl/worksheets/sheet{i}.xml", f'<worksheet xmlns="{main}"><sheetData>{xml}</sheetData></worksheet>')
    return out.getvalue()


ANNUAL_PAGE = """
<a href="/assets/2024-Telecommunications-Industry-Questionnaire-30-June-2025.xlsx">old</a>
<a href="/assets/2025-Telecommunication-Industry-Questionnaire-17-March-2026.xlsx">new</a>
<a href="/assets/Time-series-of-telecommunications-industry-questionnaire-results-2006-2024-30-June-2025.xlsx">old</a>
<a href="/assets/Time-series-of-telecommunications-industry-questionnaire-results-2006-2025-17-March-2026.xlsx">new</a>
"""
QUESTIONNAIRE = {
    "Cover Sheet ": [["", "Telecommunications Industry Questionnaire"]],
    "A - Fixed Network Retail": [
        ["A-S16", "Copper broadband subscribers", "", "65000"],
        ["", "Sheet A respondents include"],
        ["", "2degrees"],
        ["", "Spark"],
        ["", "Cells highlighted blue contain additional connections from the Commission's annual data request."],
        ["", "Not a company"],
    ],
    "B - Mobile Network Operators": [["", "Sheet B respondents"], ["", "2Degrees"], ["", "One NZ"]],
}
SERIES = {
    "Time Series": [
        ["Telecommunications Industry Questionnaire"],
        ["Ref", "Statistic ", "Definition", "2022/23", "2023/24", "2024/25", "Notes"],
        ["", "", "", "Total", "Total", "Total"],
        ["A-S14", "Satellite broadband internet subscribers", "def", "37000", "58000", "85000", "a note"],
        ["B-S9", "Subscribers using an eSIM", "def", "", "", "Confidential"],
        ["B-NC5.1", "Total 5G network coverage by land mass covered", "def", "", "0.0116", "0.035"],
        ["B-NC5.2", "Total 5G network coverage by population", "def", "0.27", "0.40", "0.51"],
    ]
}


class ProvidersAndSeriesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cli = load_cli()
        self.meta = {
            "coverage_date": "2025-06-30",
            "map_data_year": 2025,
            "provider_list": {"url": "https://www.comcom.govt.nz/assets/Provider-List.xlsx", "format": "xlsx"},
        }
        self.series_book = make_book(SERIES)

    def fetch(self, url, timeout=10):
        if "Provider-List" in url:
            raise self.cli.SkillError("HTTP 404", code="dead_link", source_url=url)
        if url == self.cli.ANNUAL_REPORT_URL:
            return ANNUAL_PAGE.encode(), url, "text/html"
        if "17-March-2026" not in url:
            raise AssertionError(f"picked an old workbook: {url}")
        return (self.series_book if "Time-series" in url else make_book(QUESTIONNAIRE)), url, "application/xlsx"

    def run_main(self, *argv: str):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(self.cli, "connectivity_metadata", return_value=dict(self.meta)), \
             mock.patch.object(self.cli, "fetch_bytes", side_effect=self.fetch), \
             mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
            code = self.cli.main([*argv, "--json"])
        return code, json.loads(out.getvalue() or err.getvalue())

    def test_providers_uses_named_respondents_when_the_linked_file_is_gone(self) -> None:
        code, data = self.run_main("providers", "--year", "2025")
        self.assertEqual(code, 0, data)
        self.assertEqual(data["status"], "partial")
        self.assertEqual(data["provider_fetch_status"], "missing_at_source")
        self.assertEqual(data["provider_source"], "questionnaire_respondents")
        self.assertEqual([p["Provider"] for p in data["providers"]], ["2degrees", "One NZ", "Spark"])
        self.assertIn("B - Mobile", data["providers"][0]["Questionnaire sections"])

    def test_series_values_gaps_and_confidential(self) -> None:
        code, data = self.run_main("series", "--topic", "satellite")
        self.assertEqual((code, data["latest_data"], data["published"]), (0, "2024/25", "2026-03-17"))
        self.assertEqual(data["series"][0]["values"][-1], {"year": "2024/25", "value": 85000})
        self.assertEqual(data["series"][0]["notes"], "a note")
        code, data = self.run_main("series", "--code", "b-s9")
        values = data["series"][0]["values"]
        self.assertEqual([v["value"] for v in values], [None, None, None])
        self.assertEqual(values[-1]["missing_reason"], "Confidential")
        # Regression: --from went by the year a period starts in, so 2025 hid the count at 30 June 2025.
        code, data = self.run_main("series", "--topic", "satellite", "--from", "2025")
        self.assertEqual((code, data["series"][0]["values"], data["complete"]), (0, [{"year": "2024/25", "value": 85000}], True))
        self.assertTrue(self.run_main("series", "--topic", "satellite", "--from", "2023")[1]["complete"])
        self.assertFalse(self.run_main("series", "--topic", "satellite", "--from", "2022")[1]["complete"])
        self.assertEqual(self.run_main("series", "--topic", "satellite", "--from", "2026")[0], 2)
        code, data = self.run_main("series", "--topic", "5g", "--from", "2025")
        self.assertEqual([len(s["values"]) for s in data["series"]], [1, 1])
        self.assertIn("share of population", data["series"][1]["unit"])
        self.assertTrue(data["complete"])
        data = self.run_main("series", "--topic", "satellite", "--from", "2010")[1]
        self.assertFalse(data["complete"])
        self.assertIn("starts at 2022/23", data["range_note"])

    def test_figures_shown_as_percentages_are_shares(self) -> None:
        # Regression: ISP-1124 says "Total number" but holds 60%, 1.7% and 2.58%; its unit was "not stated".
        rows = SERIES["Time Series"]
        self.series_book = make_book({"Time Series": [*rows[:3], ["I-1", "Business connections under 20GB", "Total number of connections", "0.6%", "0.017~", "0.0258~"],
                                                      ["I-2", "Business connections", "Total number of connections", "0.6%", "", "12"],
                                                      ["I-3", "Lines under 10Mbps", "Percent of connections", "0.6%", "0.5%", "0.4%"]]})
        one, two, three = (self.run_main("series", "--code", code)[1]["series"][0] for code in ("I-1", "I-2", "I-3"))
        self.assertEqual(([v["value"] for v in one["values"]], one["unit"][:13]), ([0.6, 0.017, 0.0258], "share, 0 to 1"))
        self.assertIn("definition doesn't describe a percentage", one["unit_note"])
        self.assertIn("only some", two["unit_note"])
        self.assertNotIn("unit_note", three)

    def test_a_series_without_a_current_figure_is_not_complete(self) -> None:
        # Regression: a series whose only cell was blank came back complete, dated to the workbook's last year.
        rows = SERIES["Time Series"]
        self.series_book = make_book({"Time Series": [*rows, ["A-1", "Dial-up lines", "Number of lines", "50", "40"], ["B-S9", "Another eSIM count", "Number", "", "", "7"]]})
        data = self.run_main("series", "--code", "A-1", "--from", "2025")[1]
        self.assertEqual((data["complete"], data["latest_data"], data["workbook_latest_year"]), (False, None, "2024/25"))
        self.assertIn("not published for this year", data["warnings"][0])
        data = self.run_main("series", "--code", "A-1")[1]
        self.assertEqual((data["complete"], data["latest_data"]), (False, "2023/24"))
        self.assertIn("no figure after 2023/24", data["warnings"][0])
        data = self.run_main("series", "--search", "eSIM")[1]
        self.assertEqual((data["complete"], data["latest_data"], len(data["warnings"])), (False, "2024/25", 1))
        self.assertIn("Confidential", data["warnings"][0])
        self.assertIn("B-S9", data["code_note"])
        # Regression: a search that matched only one of two series sharing a code didn't say the code was shared.
        self.series_book = make_book({"Time Series": [*rows, ["B-S9", "Handsets locked to network", "Number", "9", "8", "7"]]})
        data = self.run_main("series", "--search", "locked")[1]
        self.assertEqual((data["total"], data["complete"]), (1, True))
        self.assertIn("Handsets locked to network", data["code_note"])
        self.assertIn("eSIM", data["code_note"])
        # Every series shown is named, and none that is cut off by the limit.
        self.series_book = make_book({"Time Series": [*rows, *([f"Z-{n}", f"Old line {n}", "Number", "9", "8", ""] for n in range(30))]})
        for limit in (30, 3):
            data = self.run_main("series", "--search", "old line", "--limit", str(limit))[1]
            self.assertEqual((data["complete"], len(data["warnings"]), data["total"]), (False, limit, 30))

    def test_a_gap_inside_a_series_is_named(self) -> None:
        # Regression: blank years between published figures came back complete with no warning.
        head = SERIES["Time Series"][:3]
        self.series_book = make_book({"Time Series": [*head, ["G-1", "Fixed wireless", "Number", "5", "", "7"], ["G-2", "Late starter", "Number", "", "6", "7"],
                                                      ["G-3", "Withheld at first", "Number", "Confidential", "6", "7"], ["G-4", "Whole", "Number", "5", "6", "7"]]})
        for argv, words in (
            (("G-1",), "no figure for 2023/24 (not published for this year)"),
            (("G-1", "--from", "2024"), "no figure for 2023/24"),
            (("G-1", "--from", "2025"), None),
            (("G-2",), None),  # it had not started
            (("G-2", "--from", "2023"), "no figure for 2022/23"),
            (("G-2", "--from", "2024"), None),
            (("G-3",), "no figure for 2022/23 (Confidential)"),
            (("G-4", "--from", "2023"), None),
        ):
            data = self.run_main("series", "--code", *argv)[1]
            self.assertEqual((data["complete"], len(data["warnings"])), (words is None, 0 if words is None else 1), argv)
            if words:
                self.assertIn(words, data["warnings"][0])

    def test_series_units(self) -> None:
        # Regression: shares, speeds and revenue were all labelled as counts.
        for name, definition, values, unit in (
            ("Percentage of female staff (OECD question)", "Percentage of full time staff", [0.38], "share, 0 to 1"),
            ("Subscribers with download speeds less than 10Mbps", "Percent of connections with download speeds", [0.0026], "share, 0 to 1"),
            ("Residential connections with no data cap", "Total percentage of residential connections", [90], "percent"),
            ("Average inbound International (internet) data traffic (in Mbps)", "Inbound data traffic", [387000], "megabits per second"),
            ("Amount of residential unmetered and uncharged data (GB)", "Total amount", [], "gigabytes"),
            ("Fixed network line rental", "Gross retail revenue (excluding GST) from fixed line rental", [732411000], "NZD"),
            ("From domestic customers when roaming in Australia", "Revenue from domestic customers", [14379000], "NZD"),
            ("Residential Fibre100 lines", "Number of residential lines with speeds of 100Mbps", [162000], "count"),
            ("Business connections with a data allowance", "Total number of business connections", [0.017], "not stated"),
        ):
            self.assertTrue(self.cli.series_unit(name, definition, values).startswith(unit), name)

    def test_series_fails_closed(self) -> None:
        self.assertEqual(self.run_main("series", "--code", "nope")[0], 2)
        self.assertEqual(self.run_main("series", "--search", "nope")[0], 2)
        self.assertEqual(self.run_main("series", "--topic", "satellite", "--from", "2030")[0], 2)
        self.assertEqual(self.run_main("series", "--topic", "fibre")[0], 6, "missing codes must not be dropped")
        renamed = [row[:] for row in SERIES["Time Series"]]
        renamed[1][1] = "Measure"
        self.series_book = make_book({"Time Series": renamed})
        self.assertEqual(self.run_main("series", "--topic", "satellite")[0], 6)
        self.series_book = make_book({"Other": SERIES["Time Series"]})
        self.assertEqual(self.run_main("series", "--topic", "satellite")[0], 6)

    def test_nzfetch_errors_keep_their_meaning(self) -> None:
        for error, expected in (
            (self.cli.nzfetch.Blocked("HTTP 403"), "blocked_by_upstream"),
            (self.cli.nzfetch.FetchError("HTTP 404 from x"), "dead_link"),
            (self.cli.nzfetch.FetchError("HTTP 503 from x"), "network_error"),
            (self.cli.nzfetch.FetchError("network error: timed out"), "network_timeout"),
        ):
            with mock.patch.object(self.cli.nzfetch, "fetch_bytes", side_effect=error):
                with self.assertRaises(self.cli.SkillError) as ctx:
                    self.cli.fetch_bytes(self.cli.CONNECTIVITY_URL)
            self.assertEqual(ctx.exception.code, expected)


if __name__ == "__main__":
    outcome = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    )
    if not outcome.wasSuccessful():
        raise SystemExit(1)
    raise SystemExit(run_contract_test(SKILL_DIR))
