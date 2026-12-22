#!/usr/bin/env python3
"""Deterministic contract test: repository checks plus offline register checks."""
import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from xml.sax.saxutils import escape

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
sys.path.insert(0, str(SKILL / "scripts"))

import cli  # noqa: E402
import register  # noqa: E402
from contract_test import audit_skill  # noqa: E402

SHEETS = json.loads((SKILL / "tests/fixtures/register-cells.json").read_text(encoding="utf-8"))["sheets"]
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def page(updated="10 December 2026", links=1):
    link = '<a href="/assets/Russia-Sanctions-Register.xlsx">Russia Sanctions Register: updated {} [XLSX 21 MB]</a>'.format(updated)
    return "<p>" + link + '</p><p><a href="/assets/other-register.xlsx">x</a></p>' * (links - 1) + ("" if links else "")


def workbook(sheets):
    strings, output = [], io.BytesIO()
    with zipfile.ZipFile(output, "w") as book:
        names = "".join(f'<sheet name="{escape(n)}" r:id="r{i}"/>' for i, n in enumerate(sheets))
        book.writestr("xl/workbook.xml", f'<workbook xmlns="{MAIN}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>{names}</sheets></workbook>')
        book.writestr("xl/_rels/workbook.xml.rels", "<Relationships>" + "".join(
            f'<Relationship Id="r{i}" Target="worksheets/s{i}.xml"/>' for i in range(len(sheets))) + "</Relationships>")
        for i, rows in enumerate(sheets.values()):
            body = []
            for number, row in enumerate(rows, 1):
                cells = []
                for column, value in row.items():
                    strings.append(value)
                    cells.append(f'<c r="{column}{number}" t="s"><v>{len(strings) - 1}</v></c>')
                body.append(f'<row r="{number}">{"".join(cells)}</row><row/>')  # blank rows happen in the real file
            book.writestr(f"xl/worksheets/s{i}.xml", f'<worksheet xmlns="{MAIN}"><sheetData>{"".join(body)}</sheetData></worksheet>')
        book.writestr("xl/sharedStrings.xml", f'<sst xmlns="{MAIN}">' + "".join(f"<si><t>{escape(s)}</t></si>" for s in strings) + "</sst>")
    return output.getvalue()


class Sanctions(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for patch in (mock.patch.dict(os.environ, {"XDG_CACHE_HOME": folder.name}),
                      mock.patch.dict(register.MINIMUMS, {k: 1 for k in register.MINIMUMS})):
            patch.start()
            self.addCleanup(patch.stop)
        self.sheets, self.downloads = copy.deepcopy(SHEETS), 0

    def run_cli(self, *argv, json_flag=True, html=None, error=None):
        def fetch_text(url, **_):
            if error:
                raise error
            return page() if html is None else html

        def fetch_bytes(url, **_):
            self.downloads += 1
            return workbook(self.sheets), "", url

        out = io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_text", fetch_text), mock.patch.object(cli.nzfetch, "fetch_bytes", fetch_bytes), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main([*argv, *(["--json"] if json_flag else [])])
        return code, json.loads(out.getvalue()) if json_flag else out.getvalue()

    def names(self, *argv):
        code, payload = self.run_cli("search", *argv)
        self.assertEqual(code, 0, payload)
        return [(row["match"], row["name"]) for row in payload["results"]]

    def test_organisation(self):
        row = self.run_cli("search", "Rostec")[1]["results"][0]
        self.assertEqual((row["match"], row["id"], row["status"], row["sanctioned_from"]), ("exact name or alias", "ENT-58", "Sanctioned", "2022-06-08"))
        self.assertTrue(row["measures"]["asset_freeze"])

    def test_name_forms_and_near_spellings(self):
        self.assertEqual(self.names("Almaz Antey JSC")[0], ("exact name or alias", "Joint-Stock Company Almaz-Antey Corporation"))
        self.assertEqual(self.names("Obukhovsky Concern")[0][0], "every word found")
        self.assertEqual(self.names("Almaz-Antei")[0][0], "similar spelling")
        self.assertEqual(self.names("Rostec Holdings Zurich"), [("register name within the name given", "Rostec")])
        code, payload = self.run_cli("search", "Almaz-Antei")
        self.assertEqual(payload["meta"]["result"], "similar spellings only")

    def test_no_match_is_not_clearance(self):
        for json_flag in (True, False):
            code, output = self.run_cli("search", "Harmless Widgets Limited", json_flag=json_flag)
            self.assertEqual(code, 0)
            self.assertIn("This is not clearance", str(output))
            self.assertIn("2026-12-10", str(output))
        self.assertEqual(self.run_cli("search", "Harmless Widgets Limited")[1]["meta"]["result"], "no match")

    def test_legal_form_words_do_not_match_everything(self):
        self.assertEqual(self.names("Widget Joint Stock Company"), [])

    def test_person_details_and_caution(self):
        row = self.run_cli("search", "Example Fixturov", "--type", "person")[1]["results"][0]
        self.assertEqual((row["match"], row["date_of_birth"], row["place_of_birth"], row["citizenships"]),
                         ("exact name or alias", "1952-10-07", "Exampleville", ["Exampleland", "Testland"]))
        self.assertIn("does not prove this is the same person", row["note"])
        self.assertTrue(row["passport_number_on_register"])
        self.assertNotIn("X0000000", json.dumps(row))

    def test_part_known_birth_date_is_kept_as_published(self):
        self.assertEqual(self.run_cli("search", "Sample Fixturova")[1]["results"][0]["date_of_birth"], "dd/mm/1985")

    def test_ship_by_number_and_former_name(self):
        code, payload = self.run_cli("search", "IMO 9288693")
        self.assertEqual((payload["results"][0]["name"], payload["results"][0]["match"]), ("Andaman Skies", "IMO number"))
        self.assertEqual(self.names("Mirador", "--type", "ship"), [("exact name or alias", "Andaman Skies")])
        payload = self.run_cli("search", "9074729")[1]
        self.assertEqual(payload["meta"]["result"], "no match")
        self.assertIn("Russian military ships", payload["meta"]["bans_on_unnamed_ships"])

    def test_codes_stored_as_numbers_are_restored(self):
        for text, chapter, expected in (("3.06", "03", "0306"), ("27.1", "27", "2710"), ("2801.3", "28", "280130"), ("2402.1999999999998", "24", "240220"),
                                        ("22.039999999999999", "22", "2204"), ("7118.90..00.09E", "71", "7118900009"), ("0101.21", "01", "010121"),
                                        ("2710 (excl above)", "27", "2710"), ("9307.00.00", "93", "93070000")):
            self.assertEqual(register.code_digits(text, chapter), expected, text)
        self.assertEqual(register.code_span("3907.21-3907.29", "39"), ("390721", "390729"))
        self.assertIsNone(register.code_digits("see note", "39"))
        self.assertIsNone(register.code_digits("4801", "39"))

    def specific(self, code):
        rows = self.run_cli("goods", code)[1]["results"]
        return [(r["match"], r["code_as_published"]) for r in rows if r["match"] != "applies to all goods"]

    def test_goods_by_code(self):
        self.assertEqual(self.specific("0306.12"), [("covers this code", "3.06")])
        self.assertEqual(self.specific("8471.30"), [("covers this code", "8471.2999999999993")])
        self.assertEqual(self.specific("390725"), [("covers this code", "3907.21-3907.29")])
        self.assertIn(("covers part of this code", "2710.12.13"), self.specific("2710"))
        self.assertEqual(self.specific("3907.30"), [])

    def test_tariff_on_everything_is_always_shown(self):
        code, payload = self.run_cli("goods", "0402")
        self.assertEqual((payload["results"][0]["match"], payload["meta"]["result"]), ("applies to all goods", "only measures on all goods"))
        self.assertIn("not clearance", payload["meta"]["note"])

    def test_goods_by_words_and_no_match(self):
        self.assertEqual(self.run_cli("goods", "wine")[1]["results"][0]["code_as_published"], "22.04")
        self.assertEqual(self.run_cli("goods", "bananas")[1]["meta"]["result"], "no match")

    def test_unreadable_code_is_reported(self):
        self.sheets["Trade Measures"][3]["F"] = "see schedule"
        meta = self.run_cli("goods", "0402")[1]["meta"]
        self.assertEqual((meta["complete"], meta["unreadable_codes"]), (False, ["see schedule"]))

    def test_limit_reports_the_total(self):
        code, payload = self.run_cli("search", "Almaz", "--limit", "1")
        self.assertEqual((payload["meta"]["total"], payload["meta"]["returned"], payload["meta"]["complete"]), (2, 1, False))

    def test_changed_register_fails_closed(self):
        def rename(sheet, column):
            self.sheets[sheet][next(i for i, r in enumerate(self.sheets[sheet]) if "Type" in r.values())][column] = "Renamed"

        changes = {"name column": lambda: rename("Russia Sanctions Register", "J"), "ship column": lambda: rename("Ships", "C"),
                   "code column": lambda: rename("Trade Measures", "F"), "no ships sheet": lambda: self.sheets.pop("Ships"),
                   "new record type": lambda: self.sheets["Russia Sanctions Register"][8].update(A="Vessel"),
                   "bad date": lambda: self.sheets["Russia Sanctions Register"][8].update(R="soon"),
                   "bad ship number": lambda: self.sheets["Ships"][1].update(C="9288694"),
                   "new measure value": lambda: self.sheets["Russia Sanctions Register"][8].update(U="Partly")}
        for name, change in changes.items():
            with self.subTest(change=name):
                self.sheets = copy.deepcopy(SHEETS)
                change()
                code, payload = self.run_cli("search", "Rostec")
                self.assertEqual((code, payload["results"]), (6, []))

    def test_short_register_is_refused(self):
        with mock.patch.dict(register.MINIMUMS, {"people": 100}):
            self.assertEqual(self.run_cli("status")[0], 6)

    def test_page_without_a_date_or_with_two_files_is_refused(self):
        for html in ("<p>Moved</p>", page().replace("updated", "from"), page(links=2)):
            self.assertEqual(self.run_cli("status", html=html)[0], 6)

    def test_saved_copy_is_dropped_when_the_register_date_changes(self):
        first = self.run_cli("status")[1]["meta"]["retrieved_at"]
        self.assertEqual(self.run_cli("status")[1]["meta"]["retrieved_at"], first)
        self.assertEqual(self.downloads, 1)
        self.assertEqual(self.run_cli("status", html=page("11 December 2026"))[1]["meta"]["register_updated"], "2026-12-11")
        self.assertEqual(self.downloads, 2)

    def test_blocked_source_never_uses_the_saved_copy(self):
        self.run_cli("status")
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5)):
            code, payload = self.run_cli("search", "Rostec", error=error)
            self.assertEqual((code, payload["results"]), (expected, []))

    def test_bad_input(self):
        for argv in (("search", "AO"), ("search", "Путин"), ("search", "9288694"), ("search", "9288693", "--type", "person"),
                     ("search", "Rostec", "--limit", "0"), ("goods", "03"), ("goods", "84713"), ("goods", "ab"), ()):
            self.assertEqual(self.run_cli(*argv)[0], 2, argv)


def main() -> int:
    result = audit_skill(SKILL)
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Sanctions))
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + outcome.testsRun
    result["checks"].append("sanctions_fixtures")
    result["errors"].extend(f"{case.id()}: {trace.strip().splitlines()[-1]}" for case, trace in outcome.failures + outcome.errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
