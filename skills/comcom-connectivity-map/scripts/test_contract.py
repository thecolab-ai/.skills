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


if __name__ == "__main__":
    outcome = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(ComComConnectivityContractTests)
    )
    if not outcome.wasSuccessful():
        raise SystemExit(1)
    raise SystemExit(run_contract_test(SKILL_DIR))
