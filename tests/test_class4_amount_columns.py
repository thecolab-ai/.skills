"""Both Class 4 skills must read renamed amount columns, and never guess $0."""
import contextlib
import importlib.util
import io
import json
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
OLD = ("Amount_Requested_Final", "Amount_Granted_Final", "Amount_Refunded_Clean")
NEW = ("Amount_Requested", "Amount_Granted", "Amount_Refunded")

# Two real rows from the DIA file as published on 12 July 2026, trimmed to the columns used.
HEADER = (
    "Society_Name,Organisation_Name,Final_Organisation_Name,Status,{0},{1},Date_of_Accept/Decline,"
    "Year_of_Accept/Decline,Category_1,Category_2,{2},Territorial_Local_Authority,Region\n"
)
ROWS = (
    "Pub Charity Limited,THE KAITAIA SCHOOL BOARD OF TRUSTEES,THE KAITAIA SCHOOL BOARD OF TRUSTEES,Accepted,"
    "6670.04,6670.04,23/04/2021,2021,RESEARCH AND EDUCATION,EDUCATIONAL SCHOOL COLLEGES KAUPAPA,19.6,FAR NORTH,Northland\n"
    "Pub Charity Limited,THAMES MUSEUM SOCIETY INCORPORATED,THAMES MUSEUM SOCIETY,Declined,"
    "1743.99,0,4/05/2021,2021,ARTS AND CULTURE,MUSEUM ART GALLERY,0,THAMES-COROMANDEL,Waikato\n"
)


def run(skill: str, body: str, *argv: str) -> tuple[int, str, str]:
    path = ROOT / "skills" / skill / "scripts" / "cli.py"
    spec = importlib.util.spec_from_file_location(f"amounts_{skill.replace('-', '_')}", path)
    assert spec and spec.loader
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)

    def fetch(url, **_kwargs):
        if "/api/3/action/" in url:
            raise cli.nzfetch.FetchError("offline")
        return body.encode(), "text/csv", url

    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), \
         mock.patch("sys.argv", ["cli.py", *argv]), \
         contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main()
        except SystemExit as exc:
            code = exc.code
    return code or 0, out.getvalue(), err.getvalue()


def totals(skill: str, body: str) -> tuple[float, float, float]:
    if skill == "nz-grants":
        code, out, err = run(skill, body, "class4", "--json")
        assert code == 0, err
        found = json.loads(out)["totals"]
        return found["requested"], found["granted"], found["refunded"]
    code, out, err = run(skill, body, "funders", "--json")
    assert code == 0, err
    record = json.loads(out)["records"][0]
    return record["requested"], record["granted"], record["refunded"]


COMMANDS = (("nz-grants", "class4"), ("class4-grants-nz", "grants"), ("class4-grants-nz", "recipients"))


class Class4AmountColumnTests(unittest.TestCase):
    def test_both_header_sets_give_the_same_real_totals(self):
        for skill in ("nz-grants", "class4-grants-nz"):
            for headers in (OLD, NEW):
                with self.subTest(skill=skill, headers=headers):
                    self.assertEqual(totals(skill, HEADER.format(*headers) + ROWS), (8414.03, 6670.04, 19.6))

    def test_rows_and_text_output_show_the_amount(self):
        body = HEADER.format(*NEW) + ROWS
        for skill, command in COMMANDS[:2]:
            with self.subTest(skill=skill):
                record = json.loads(run(skill, body, command, "--json")[1])["records"][0]
                self.assertEqual(record["Amount_Granted"], "6670.04")
                self.assertEqual(record["Amount_Granted_Final_Number"], 6670.04)
                text = run(skill, body, command)[1]
                self.assertIn("granted $6,670.04", text)
                self.assertNotIn("None", text)
                self.assertIn("2021-05-04", text)

    def test_missing_amount_column_is_a_schema_failure(self):
        for skill, command in COMMANDS:
            for index in range(3):
                names = list(NEW)
                names[index] = "Renamed_Again"
                with self.subTest(skill=skill, command=command, missing=NEW[index]):
                    code, out, err = run(skill, HEADER.format(*names) + ROWS, command, "--json")
                    self.assertEqual((code, out), (6, ""))
                    self.assertIn(NEW[index], err)

    def test_missing_filter_column_and_empty_file_are_schema_failures(self):
        body = HEADER.format(*NEW) + ROWS
        for skill, command in COMMANDS:
            with self.subTest(skill=skill, command=command):
                renamed = body.replace("Territorial_Local_Authority", "District")
                self.assertEqual(run(skill, renamed, command, "--tla", "Far North", "--json")[0], 6)
                self.assertEqual(run(skill, HEADER.format(*NEW), command, "--json")[0], 6)

    def test_unreadable_amounts_are_counted(self):
        body = HEADER.format(*NEW) + ROWS.replace("6670.04,6670.04", "6670.04,NZD6670.04")
        for skill, command in COMMANDS:
            with self.subTest(skill=skill, command=command):
                code, out, err = run(skill, body, command, "--json")
                self.assertEqual(code, 0, err)
                self.assertEqual(json.loads(out)["unreadable_amounts"], 1)
                self.assertIn("warning", err)

    def test_null_refund_is_blank_not_unreadable(self):
        # One society's 2024 rows hold the text NULL in the refund column.
        body = HEADER.format(*NEW) + ROWS.replace(",19.6,", ",NULL,")
        for skill, command in COMMANDS:
            with self.subTest(skill=skill, command=command):
                code, out, err = run(skill, body, command, "--json")
                self.assertEqual((code, json.loads(out)["unreadable_amounts"]), (0, 0))
                self.assertNotIn("warning", err)


if __name__ == "__main__":
    unittest.main()
