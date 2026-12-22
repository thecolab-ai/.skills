#!/usr/bin/env python3
"""Offline tests using trimmed copies of MPI workbooks and the forestry regulations."""
import contextlib
import copy
import io
import json
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import cli
import source
from source import Page, SkillError
from workbook import WorkbookError, read_sheet

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
SHEETS = {name: {int(r): {int(c): (float(v) if isinstance(v, (int, float)) else v) for c, v in row.items()} for r, row in rows.items()}
          for name, rows in json.loads((FIXTURES / "sheets.json").read_text(encoding="utf-8")).items()}
LAW = (FIXTURES / "schedule-4.xml").read_bytes()
NOW = "2026-12-22T00:00:00Z"


def edited(name: str, changes: dict) -> dict:
    rows = copy.deepcopy(SHEETS[name])
    for (r, c), value in changes.items():
        if value is None:
            rows[r].pop(c, None)
        else:
            rows[r][c] = value
    return rows


def workbook(cells: str, shared: str = "<si><t>Pruned </t></si><si><r><t>Two</t></r><r><t> parts</t></r></si>") -> bytes:
    main = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {main} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="One" r:id="a"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="a" Target="worksheets/s.xml"/></Relationships>')
        z.writestr("xl/sharedStrings.xml", f"<sst {main}>{shared}</sst>")
        z.writestr("xl/worksheets/s.xml", f"<worksheet {main}><sheetData>{cells}</sheetData></worksheet>")
    return out.getvalue()


def damaged_zip(body: bytes, member: str) -> bytes:
    """The same ZIP with an intact directory but one member's compressed data damaged, which raises zlib.error."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(body)) as source, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for name in source.namelist():
            target.writestr(name, source.read(name))
        offset = target.getinfo(member).header_offset + 30 + len(member)
    broken = bytearray(out.getvalue())
    broken[offset] = 0xFF
    return bytes(broken)


class WorkbookTests(unittest.TestCase):
    def test_cells(self):
        body = workbook('<row r="2"><c r="A2" t="s"><v>0</v></c><c r="AA2"><v>12.5</v></c><c r="B2" s="1"/><c r="C2" t="s"><v>1</v></c></row>')
        self.assertEqual(read_sheet(body, "One"), {2: {1: "Pruned", 27: 12.5, 3: "Two parts"}})

    def test_failures(self):
        for body, name in ((workbook(""), "Two"), (b"<html>", "One"), (workbook('<row r="1"><c r="A1" t="e"><v>#REF!</v></c></row>'), "One"),
                           (workbook('<row r="1"><c r="A1" t="s"><v>9</v></c></row>'), "One")):
            with self.assertRaises(WorkbookError):
                read_sheet(body, name)
        # Regression: damaged data inside an intact ZIP raised zlib.error instead.
        for member in ("xl/workbook.xml", "xl/sharedStrings.xml", "xl/worksheets/s.xml"):
            with self.subTest(member), self.assertRaises(WorkbookError):
                read_sheet(damaged_zip(workbook(""), member), "One")


class SheetTests(unittest.TestCase):
    def fails(self, function, *arguments) -> None:
        with self.assertRaises(SkillError) as caught:
            function(*arguments)
        self.assertEqual(caught.exception.code, 6)

    def test_area(self):
        records, as_at, _ = cli.parse_area(SHEETS["area"], "cypress species")
        self.assertEqual(as_at, "2021-04-01")
        self.assertEqual((records[-1]["area"], records[-1]["total"]), ("New Zealand", 9970))
        self.assertEqual(sum(r["level"] == "wood supply region" for r in records), 9)
        withheld = [r for r in records if r["withheld_age_classes"]]
        self.assertTrue(withheld)  # 'C' is a withheld figure, never zero
        self.assertIsNone(withheld[0]["by_age_class_years"].get(withheld[0]["withheld_age_classes"][0], None))

    def test_area_changes_fail(self):
        head = next(r for r, x in SHEETS["area"].items() if x.get(2) == "Territorial Authority")
        self.fails(cli.parse_area, SHEETS["area"], "radiata pine")
        self.fails(cli.parse_area, edited("area", {(head, 3): "0-4"}), "cypress species")
        self.fails(cli.parse_area, edited("area", {(head + 2, 5): None}), "cypress species")
        self.fails(cli.parse_area, edited("area", {(94, 14): 12000.0}), "cypress species")
        far = next(r for r, x in SHEETS["area"].items() if x.get(2) == "Far North District")
        self.fails(cli.parse_area, edited("area", {(far, 2): None}), "cypress species")
        self.fails(cli.parse_area, {r: x for r, x in SHEETS["area"].items() if r < 80}, "cypress species")

    def test_a_row_with_no_figures_is_not_a_region(self):
        """Regression: a district left blank became the region's name, so Northland's total was given as Far North's."""
        rows = SHEETS["area"]
        regions = [r["area"] for r in cli.parse_area(rows, "cypress species")[0] if r["level"] == "wood supply region"]
        self.assertEqual((regions[0], len(regions)), ("Northland", 9))
        for label in ("Far North District", "Region total", "North Island total", "New Zealand total"):
            at = next(r for r, cells in rows.items() if cells.get(2) == label)
            self.fails(cli.parse_area, {**rows, at: {2: label}}, "cypress species")

    def test_known_parts_never_pass_the_total(self):
        """Regression: one missing part switched off the check, so contradictory figures were printed."""
        row = {cli.footnoted(cells.get(1)): r for r, cells in SHEETS["national"].items()}[2026]
        whole = SHEETS["national"][row][19]
        cli.parse_national(edited("national", {(row, 9): ".."}))
        self.fails(cli.parse_national, edited("national", {(row, 9): "..", (row, 17): whole + 100}))
        for label, total in (("North Island total", "New Zealand total"), ("Region total", "New Zealand total")):
            at, end = (next(r for r, cells in SHEETS["area"].items() if cells.get(2) == name) for name in (label, total))
            self.assertTrue(cli.parse_area(edited("area", {(at, 14): "C"}), "cypress species"))
            self.fails(cli.parse_area, edited("area", {(at, 14): "C", (end, 14): 100.0}), "cypress species")
        self.assertEqual([cli.disagrees(p, w, 5) for p, w in (([10, None], 100), ([106, None], 100), ([90, 0], 100), ([96, 0], 100), ([1], None))], [False, True, True, False, False])

    def test_national_harvest(self):
        got = cli.parse_national(SHEETS["national"])[-1]
        self.assertEqual((got["year_ended_31_march"], got["status"], got["total"], got["planted_forest"]["saw_logs"]), (2026, "provisional", 32275.475, 7125.16))
        self.assertEqual(got["indigenous_forest"]["export_logs"], 0)  # the source defines '-' as nil
        self.fails(cli.parse_national, edited("national", {(6, 16): "sales"}))
        self.fails(cli.parse_national, edited("national", {(7, 3): "(cubic metres)"}))
        self.fails(cli.parse_national, edited("national", {(83, 10): None}))
        self.fails(cli.parse_national, edited("national", {(83, 19): 99.0}))

    def test_regional_harvest(self):
        records, notes = cli.parse_regions(SHEETS["regions"])
        latest = {r["area"]: r["total"] for r in records if r["year_ended_31_march"] == 2026}
        self.assertEqual((latest["Northland"], latest["Otago / Southland"]), (2670, 2900))
        self.assertIsNone(latest["Auckland"])
        self.assertIn("Auckland", " ".join(notes))
        self.assertIn(2005, {r["year_ended_31_march"] for r in records})  # printed as '2005 5'
        self.fails(cli.parse_regions, edited("regions", {(6, 27): None}))
        self.fails(cli.parse_regions, edited("regions", {(4, 27): "latest"}))
        self.fails(cli.parse_regions, edited("regions", {(5, 3): "(tonnes)"}))

    def test_exports(self):
        names, quarters, figures = cli.parse_exports(SHEETS["exports"], "Sawn Timber Exports by Port")
        self.assertEqual(quarters[0], ("2026-09", "provisional"))
        self.assertEqual(figures["Tauranga", "2026-09"], (330618.927, 209487.993))
        self.assertIn(("2022-03", None), quarters)  # printed as 'Mach 2022'
        self.assertIn("Port Chalmers", names)
        self.fails(cli.parse_exports, SHEETS["exports"], "Log Exports")
        self.fails(cli.parse_exports, edited("exports", {(5, 2): "(tonnes)"}), "Sawn Timber")
        self.fails(cli.parse_exports, edited("exports", {(3, 4): "March 2026"}), "Sawn Timber")
        self.fails(cli.parse_exports, edited("exports", {(3, 4): "Later 2026"}), "Sawn Timber")
        self.fails(cli.parse_exports, {r: x for r, x in SHEETS["exports"].items() if x.get(1) != "Grand Total"}, "Sawn Timber")
        port = next(r for r, x in SHEETS["exports"].items() if x.get(1) == "Tauranga")
        self.fails(cli.parse_exports, edited("exports", {(port, 1): None}), "Sawn Timber")

    def test_missing_is_not_zero(self):
        self.assertEqual([cli.amount(v) for v in (None, "..", "C", "-", 0.0, 2.5)], [None, None, None, 0, 0, 2.5])
        self.fails(cli.amount, "n/a")


class ScheduleTests(unittest.TestCase):
    def test_tables(self):
        got = cli.parse_schedule(LAW)
        self.assertEqual(got["as_at"], "2026-07-01")
        gisborne = got["tables"]["radiata"]["columns"].index("Gis")
        self.assertEqual(got["tables"]["radiata"]["values"]["16"][gisborne], 410)
        self.assertEqual(got["tables"]["radiata"]["values"]["50"][0], 1313)
        self.assertIsNone(got["tables"]["other"]["values"]["50"][2])  # exotic hardwoods stop early

    def test_bundled_copy_matches_the_regulation(self):
        saved = json.loads(cli.BUNDLED.read_text(encoding="utf-8"))
        live = cli.parse_schedule(LAW)
        self.assertEqual((saved["tables"], saved["as_at"]), (live["tables"], live["as_at"]))

    def test_changes_fail(self):
        for old, new in ((b"tonnes of carbon dioxide per hectare", b"kilograms"), (b">Gis<", b">Gisb<"), (b"means Gisborne", b"means Tairawhiti"),
                         (b">1,313<", b">1.313.0<"), (b"2026-07-01", b""), (b'date.terminated="nulldate"', b'date.terminated="2027-01-01"'),
                         (b"Carbon stock per hectare for Douglas fir", b"Carbon for Douglas fir")):
            self.assertIn(old, LAW)
            with self.assertRaises(SkillError) as caught:
                cli.parse_schedule(LAW.replace(old, new))
            self.assertEqual(caught.exception.code, 6)
        with self.assertRaises(SkillError):
            cli.parse_schedule(LAW[:20000])


class CommandTests(unittest.TestCase):
    def run_cli(self, *arguments: str, fetch=None) -> tuple:
        out = io.StringIO()
        with mock.patch.object(cli, "fetch", **(fetch or {"return_value": Page(LAW, NOW)})), mock.patch.object(cli, "remember"), contextlib.redirect_stdout(out):
            code = cli.main([*arguments, "--json"])
        return code, json.loads(out.getvalue())

    def test_carbon_row(self):
        code, got = self.run_cli("carbon", "--forest", "radiata", "--region", "canterbury", "--age", "16")
        row = got["results"][0]
        self.assertEqual((code, row["region_code"], row["carbon_stock"], row["unit"], row["as_at"], got["meta"]["data_from"]),
                         (0, "C/W", 205, "tonnes of carbon dioxide per hectare", "2026-07-01", "live regulation"))
        self.assertIn("not yearly credits", " ".join(got["meta"]["notes"]))
        self.assertEqual(len(self.run_cli("carbon", "--forest", "indigenous")[1]["results"]), 51)

    def test_blocked_site_uses_the_labelled_copy(self):
        for code in (4, 5):
            status, got = self.run_cli("carbon", "--forest", "douglas-fir", "--age", "26", fetch={"side_effect": SkillError(code, "network error: x")})
            self.assertEqual((status, got["results"][0]["carbon_stock"], got["meta"]["data_from"]), (0, 436, "bundled copy"))
            self.assertTrue(got["meta"]["notes"][0].startswith("BUNDLED COPY"))
        # A changed regulation must not fall back quietly to old figures.
        self.assertEqual(self.run_cli("carbon", "--forest", "douglas-fir", fetch={"return_value": Page(LAW.replace(b"Schedule", b"x").replace(b"per hectare", b"x"), NOW)})[0], 6)

    def test_bad_input(self):
        for arguments in (("carbon", "--forest", "radiata"), ("carbon", "--forest", "radiata", "--region", "South"), ("carbon", "--forest", "indigenous", "--region", "Gis"),
                          ("carbon", "--forest", "indigenous", "--age", "51"), ("carbon", "--forest", "oak"), ("harvest", "--years", "0")):
            self.assertEqual(self.run_cli(*arguments)[0], 2, arguments)
        self.assertEqual(cli.region_code("S"), "S")
        self.assertEqual(cli.region_code("h/sni"), "H/SNI")

    def test_export_command(self):
        with mock.patch.object(cli, "link", return_value="https://www.canopy.govt.nz/x.xlsx"), \
                mock.patch.object(cli, "sheet", return_value=(SHEETS["exports"], NOW)):
            code, got = self.run_cli("exports", "--product", "sawn-timber", "--by", "port", "--name", "napier", "--quarters", "2")
            self.assertEqual((code, [r["quarter_ended"] for r in got["results"]]), (0, ["2026-09", "2026-06"]))
            self.assertEqual(self.run_cli("exports", "--product", "sawn-timber", "--by", "port", "--name", "Fiji")[0], 2)
            self.assertIs(got["meta"]["complete"], True)
            self.assertIs(self.run_cli("exports", "--product", "sawn-timber", "--by", "port", "--quarters", "99")[1]["meta"]["complete"], False)
        broken = edited("exports", {(6, 2): 1.0})
        with mock.patch.object(cli, "link", return_value="x"), mock.patch.object(cli, "sheet", return_value=(broken, NOW)):
            self.assertEqual(self.run_cli("exports", "--product", "sawn-timber", "--by", "port")[0], 6)

    def test_missing_figures_are_not_called_complete(self):
        """Regression: Auckland's harvest came back as five nulls marked complete."""
        def ask(name, *argv):
            with mock.patch.object(cli, "link", return_value="x"), mock.patch.object(cli, "sheet", return_value=(SHEETS[name], NOW)):
                return self.run_cli(*argv)[1]

        got = ask("regions", "harvest", "--region", "Auckland", "--years", "2")
        self.assertEqual(([r["total"] for r in got["results"]], got["meta"]["complete"]), ([None, None], False))
        self.assertIn("no figure for Auckland in 2025, 2026", " ".join(got["meta"]["notes"]))
        self.assertIs(ask("regions", "harvest", "--region", "Northland", "--years", "2")["meta"]["complete"], True)

    def test_a_missing_figure_only_affects_answers_that_use_it(self):
        """Regression: one withheld figure elsewhere refused the whole table, and '..' in an age class read as complete."""
        def ask(rows, *argv):
            with mock.patch.object(cli, "link", return_value="x"), mock.patch.object(cli, "sheet", return_value=(rows, NOW)):
                return self.run_cli(*argv)

        row = {cli.footnoted(cells.get(1)): r for r, cells in SHEETS["national"].items()}[2025]
        for mark in ("C", ".."):
            harvest = edited("national", {(row, 12): mark})
            code, got = ask(harvest, "harvest", "--years", "1")
            self.assertEqual((code, got["results"][0]["year_ended_31_march"], got["meta"]["complete"]), (0, 2026, True))
            code, got = ask(harvest, "harvest", "--years", "2")
            self.assertEqual((code, got["meta"]["complete"]), (0, False))
            self.assertIn("planted forest peeler logs in 2025", " ".join(got["meta"]["notes"]))
            port = next(r for r, cells in SHEETS["exports"].items() if cells.get(1) == "Tauranga")
            exports = edited("exports", {(port, 2): mark})
            command = ("exports", "--product", "sawn-timber", "--by", "port", "--name")
            code, got = ask(exports, *command, "Napier")
            self.assertEqual((code, got["meta"]["complete"]), (0, True))
            code, got = ask(exports, *command, "Tauranga")
            self.assertEqual((code, got["results"][0]["quantity"], got["meta"]["complete"]), (0, None, False))
            self.assertIn("Tauranga 2026-09", " ".join(got["meta"]["notes"]))
        self.assertEqual(ask(edited("exports", {(port, 2): 9e9}), *command, "Napier")[0], 6)
        # Regression: known ports 100 cubic metres above the total passed when another port was missing.
        gisborne, end = (next(r for r, cells in SHEETS["exports"].items() if cells.get(1) == name) for name in ("Gisborne", "Grand Total"))
        known = SHEETS["exports"][end][2] - (cli.amount(SHEETS["exports"][gisborne][2]) or 0)
        self.assertEqual([ask(edited("exports", {(gisborne, 2): "..", (end, 2): known + off}), *command, "Napier")[0] for off in (0.0, -100.0)], [0, 6])
        far = next(r for r, cells in SHEETS["area"].items() if cells.get(2) == "Far North District")
        page = mock.Mock(body=b'<a href="/assets/content-blocks/downloads/2021-NEFD-tables.xlsx">')
        for mark, complete in ((SHEETS["area"][far][3], True), ("..", False)):
            with mock.patch.object(cli, "sheet", return_value=(edited("area", {(far, 3): mark}), NOW)):
                code, got = self.run_cli("area", "Far North District", "--species", "cypress", fetch={"return_value": page})
            self.assertEqual((code, got["meta"]["complete"], got["results"][0]["missing_age_classes"]), (0, complete, [] if complete else [cli.AGES[0]]))
        # A withheld island or country total does not refuse a district's own figures.
        for label in ("North Island total", "New Zealand total"):
            at = next(r for r, cells in SHEETS["area"].items() if cells.get(2) == label)
            self.assertEqual(len(cli.parse_area(edited("area", {(at, 14): "C"}), "cypress species")[0]), len(cli.parse_area(SHEETS["area"], "cypress species")[0]))

    def test_missing_harvest_year_is_an_error(self):
        # The trimmed fixture holds 1951 and 2024 to 2026.
        def harvest(rows, years):
            with mock.patch.object(cli, "link", return_value="x"), mock.patch.object(cli, "sheet", return_value=(rows, NOW)):
                return self.run_cli("harvest", "--years", years)

        code, got = harvest(SHEETS["national"], "3")
        self.assertEqual((code, [r["year_ended_31_march"] for r in got["results"]]), (0, [2024, 2025, 2026]))
        self.assertIs(got["meta"]["complete"], True)
        self.assertEqual(harvest(SHEETS["national"], "4")[0], 6)
        # Regression: asking for more years than the table holds gave a short answer without a word.
        recent = {r: c for r, c in SHEETS["national"].items() if cli.footnoted(c.get(1)) != 1951}
        code, got = harvest(recent, "50")
        self.assertEqual((code, len(got["results"]), got["meta"]["complete"], got["meta"]["first_year"]), (0, 3, False, 2024))
        self.assertIn("3 of the 50 years", " ".join(got["meta"]["notes"]))
        row = next(r for r, cells in SHEETS["national"].items() if cli.footnoted(cells.get(1)) == 2025)
        last = next(r for r, cells in SHEETS["national"].items() if cli.footnoted(cells.get(1)) == 2026)
        for label in ("2026 (provisional)", None):
            self.assertEqual(harvest(edited("national", {(last, 1): label}), "2")[0], 6)
        code, got = harvest(edited("national", {(row, 1): "2025 (revised)"}), "3")
        self.assertEqual((code, got["results"]), (6, []))
        self.assertIn("2025", got["error"]["message"])

    def test_missing_download_and_outage(self):
        page = {"return_value": Page(b"<a href='/other'>", NOW)}
        for arguments in (("harvest",), ("exports",), ("area",)):
            self.assertEqual(self.run_cli(*arguments, fetch=page)[0], 6, arguments)
            self.assertEqual(self.run_cli(*arguments, fetch={"side_effect": SkillError(5, "network error: down")})[0], 5)

    def test_blocked_errors_from_the_fetcher(self):
        with mock.patch.object(source.nzfetch, "fetch_bytes", side_effect=source.nzfetch.Blocked("wall")), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["harvest", "--json"]), 4)
        self.assertEqual(json.loads(out.getvalue())["results"], [])


def passed() -> bool:
    suite = unittest.defaultTestLoader.loadTestsFromName(__name__)
    out = io.StringIO()
    result = unittest.TextTestRunner(stream=out).run(suite)
    if not result.wasSuccessful():
        import sys
        print(out.getvalue(), file=sys.stderr)
    return result.wasSuccessful() and result.testsRun > 0


if __name__ == "__main__":
    unittest.main()
