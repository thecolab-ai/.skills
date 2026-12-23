#!/usr/bin/env python3
"""Deterministic contract and offline tests for nzqa-ncea-stats."""
from __future__ import annotations

import contextlib
import copy
import csv
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SKILL_DIR / "scripts"), str(SKILL_DIR.parents[1] / "lib")]

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402

FILES = json.loads((SKILL_DIR / "tests" / "fixtures" / "files.json").read_text(encoding="utf-8"))
STATS = "/ncea/understanding-secondary-quals/secondary-school-stats/"
FOLDER = "/assets/Qualifications-standards/Secondary-school-statistics/2025/any-folder/"


def run(argv: list[str], change=None, encoding: str = "utf-8", years: str = "2024 2025") -> tuple[int, dict]:
    files = copy.deepcopy(FILES)
    if change:
        change(files)

    def fetch(url, **_kwargs):
        if url == cli.INDEX:
            body = f'<a href="{STATS}data-2018/">2018</a>' + "".join(f'<a href="{STATS}{y}/">{y}</a>' for y in years.split())
        elif url.endswith("/"):
            body = "".join(f'<a href="{FOLDER}{name}">CSV</a>' for name in files)
        else:
            out = io.StringIO()
            csv.writer(out, quoting=csv.QUOTE_ALL).writerows(files[url.rsplit("/", 1)[-1]])
            return out.getvalue().encode(encoding), "text/csv", url
        return body.encode(), "text/html", url

    out = io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    return code, json.loads(out.getvalue())


class NceaTests(unittest.TestCase):
    def fails(self, argv, expected, change=None, **kwargs):
        code, data = run(argv, change, **kwargs)
        self.assertEqual((code, data["error"]["code"], data["results"]), (expected, expected, []), argv)
        return data["error"]["message"]

    def test_attainment_uses_the_right_file_and_labels_it(self):
        code, data = run(["attainment", "--level", "2", "--region", "northland"])
        self.assertEqual(code, 0)
        self.assertEqual([(r["academic_year"], r["current_year_rate_percent"], r["cumulative_rate_percent"]) for r in data["results"]], [(2016, 73.8, 77.4), (2025, 70.5, 73.8)])
        self.assertEqual({r["year_level"] for r in data["results"]}, {12})
        self.assertEqual((data["meta"]["latest_data"], data["meta"]["file_dated"]), ("2025", "2026-03-02"))
        level_one = run(["attainment", "--level", "1"])[1]
        self.assertEqual(level_one["results"][0]["students_counted"], "students entered for 80 or more credits")
        self.assertTrue(any("Do not compare" in w for w in level_one["meta"]["warnings"]))

    def test_empty_group_does_not_select_everyone(self):
        for blank in ("", " ", "---"):
            with mock.patch.object(cli, "load", side_effect=AssertionError("fetched")):
                self.fails(["attainment", "--level", "2", "--region", blank], 2)

    def test_literacy_numeracy_requirements(self):
        for level, current, cumulative in (("literacy", 64.2, 79.0), ("numeracy", 61.0, 78.4),
                                           ("literacy-numeracy", 55.4, 73.8)):
            code, data = run(["attainment", "--level", level, "--year", "2025"])
            self.assertEqual(code, 0, data)
            row, = data["results"]
            self.assertEqual((row["year_level"], row["students"]), (11, 70654))
            self.assertEqual((row["current_year_rate_percent"], row["cumulative_rate_percent"]), (current, cumulative))
            self.assertTrue(any("requirement" in warning for warning in data["meta"]["warnings"]))
        code, data = run(["attainment", "--level", "literacy-numeracy", "--region", "northland", "--year-level", "13"])
        self.assertEqual(code, 0, data)
        row, = data["results"]
        self.assertEqual((row["qualification"], row["year_level"], row["group"]), ("Level 1 Literacy and Numeracy", 13, "Northland"))
        self.assertEqual(row["students_counted"], "students enrolled")

    def test_bad_attainment_rows_leave_other_years_intact(self):
        for value in ("-1", "N/A", "999999", "51500", "conflict", "repeat", "bad rate"):
            with self.subTest(value=value):
                def change(files):
                    rows = next(v for k, v in files.items() if "Literacy" in k and "National-2025" in k)
                    earlier = ["11", "Level 1 Literacy", "2016", "1", "0.865", "0.853", "52704", "52006", "60942", ""]
                    rows.append(earlier)
                    if value in ("conflict", "repeat"):
                        rows.append(earlier.copy())
                        if value == "conflict":
                            rows[-1][4] = "0.111"
                    elif value == "bad rate":
                        earlier[4] = "NaN"
                    else:
                        earlier[6] = value

                code, data = run(["attainment", "--level", "literacy"], change)
                self.assertEqual(code, 0)
                years = [r["academic_year"] for r in data["results"]]
                self.assertEqual(years, [2016, 2025] if value == "repeat" else [2025])
                if value != "repeat":
                    self.assertFalse(data["meta"]["complete"])
                    warning = " ".join(data["meta"]["warnings"])
                    self.assertIn("New Zealand, Year 11, Level 1 Literacy (2016)", warning)
                    self.assertIn("skipped 2" if value == "conflict" else "skipped 1", warning)

    def test_missing_years_are_said(self):
        # Regression: a year with no row was left out without a word. These files hold only some years.
        for argv, words in (
            (["attainment", "--level", "2", "--region", "northland"], "Northland, Year 12 (2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024)"),
            (["attainment", "--level", "2", "--region", "northland", "--year", "2020"], None),
            (["subject", "physics"], "was not offered, was renamed"),
        ):
            code, data = run(argv)
            gaps = [w for w in data["meta"].get("warnings", []) if w.startswith("INCOMPLETE")]
            if words:
                self.assertEqual((code, data["meta"]["complete"]), (0, False), argv)
                self.assertIn(words, gaps[0])
        code, data = run(["attainment", "--level", "2", "--region", "northland", "--year", "2025"])
        self.assertEqual((code, data["meta"]["complete"]), (0, True), data["meta"])

        # Regression: a level the subject never had in this file was an empty answer called complete.
        code, data = run(["subject", "Physics, Earth and Space Science", "--level", "2", "--year", "2025"])
        self.assertEqual((code, data["results"], data["meta"]["complete"]), (0, [], False))
        self.assertIn("no rows in any year", " ".join(data["meta"]["warnings"]))

        # Regression: so was a subject whose first year is after the last year asked for.
        code, data = run(["subject", "Physics, Earth and Space Science", "--to", "2024"])
        self.assertEqual((code, data["results"], data["meta"]["complete"]), (0, [], False))
        self.assertIn("Physics, Earth and Space Science, Level 1 (", " ".join(data["meta"]["warnings"]))

        def drop(files):
            for name, rows in files.items():
                if name.startswith("Enrolment") and "Region" in "".join(rows[0]):
                    rows[:] = [rows[0], *(r for r in rows[1:] if not ("Northland" in r and "2025" in r))]
        data = run(["attainment", "--level", "2", "--region", "northland", "--year", "2025"], drop)[1]
        self.assertEqual((data["results"], data["meta"]["complete"]), ([], False), data["meta"])
        self.assertIn("Northland, Year 12 (2025)", " ".join(data["meta"]["warnings"]))

    def test_a_group_with_no_rows_at_all_is_named(self):
        # Regression: a region with no row for a subject in any year was left out of --region all without a word.
        def drop(files):
            for name, rows in files.items():
                if name.startswith("Enrolment") and "Region" in "".join(rows[0]):
                    region = rows[0].index("Region")
                    extra = list(next(r for r in rows[1:] if r[region] == "Northland"))
                    extra[region], extra[rows[0].index("Qualification")] = "Elsewhere", "Another Qualification"
                    rows.append(extra)
        for argv, named in ((["--region", "all"], True), (["--region", "northland"], False)):
            code, data = run(["attainment", "--level", "2", "--year", "2025", *argv], drop)
            words = " ".join(data["meta"]["warnings"])
            self.assertEqual((code, "no rows in any year for" in words and "Elsewhere, Year 12" in words), (0, named), words)
            if named:
                self.assertFalse(data["meta"]["complete"])

    def test_similar_subjects_are_kept_apart_but_mentioned(self):
        data = run(["subject", "physics"])[1]
        self.assertEqual({r["subject"] for r in data["results"]}, {"Physics"})
        self.assertTrue(any("Physics, Earth and Space Science (2025-2025)" in w for w in data["meta"]["warnings"]))

    def test_withheld_figures_are_not_zero(self):
        data = run(["scholarship", "latin", "--region", "all"])[1]
        rows = {r["group"]: r for r in data["results"]}
        self.assertIsNone(rows["Otago"]["scholarship_percent"])
        self.assertTrue(rows["Otago"]["small_cohort"])
        self.assertEqual(rows["Waikato"]["scholarship_percent"], 0.0)
        self.assertTrue(any("They are not zero" in w for w in data["meta"]["warnings"]))
        hangarau = run(["subject", "hangarau", "--year", "2019", "--level", "1"])[1]["results"][0]
        self.assertIsNone(hangarau["achieved_percent"])

    def test_standard(self):
        data = run(["standard", "91164", "--year", "2025"])[1]
        self.assertEqual((data["results"][0]["excellence_percent"], data["results"][0]["credits"]), (16.5, 5))
        self.fails(["standard", "1"], 2)

    def test_school_level_is_ruled_out(self):
        for argv in (["attainment", "--level", "2", "--region", "all"], ["subject", "physics"], ["files"]):
            self.assertIn("no results for individual schools", run(argv)[1]["meta"]["warnings"][0])

    def test_bad_input(self):
        self.assertIn("Auckland", self.fails(["attainment", "--level", "2", "--region", "atlantis"], 2))
        self.fails(["subject", "wizardry"], 2)
        self.fails(["attainment", "--level", "2", "--region", "all", "--gender", "all"], 2)
        self.fails(["subject", "physics", "--year", "1990"], 2)
        self.fails(["subject", "physics", "--year", "2025", "--from", "2019"], 2)
        # A mistake in the years is reported even when NZQA can't be reached.
        for years in (["--from", "2025", "--to", "2019"], ["--year", "2025", "--from", "2019"]):
            with mock.patch.object(cli, "load", side_effect=AssertionError("fetched")):
                self.fails(["subject", "physics", *years], 2)
        # Regression: year 0 was read as no year at all, and every year came back.
        for years in (["--year", "0"], ["--from", "0"], ["--to", "0"], ["--year", "0", "--from", "2025"], ["--from", "2025", "--to", "0"]):
            self.fails(["subject", "physics", *years], 2)
        self.fails(["files", "--year", "0"], 2)
        self.fails(["files", "--year", "1999"], 2)
        self.fails(["attainment"], 2)

    def test_older_windows_encoding_is_read(self):
        def macron(files):
            rows = files["Subject-Attainment-Statistics-National-2025-20260302.csv"]
            rows[1][rows[0].index("Secondary Subject")] = "Gärten"
        self.assertEqual(run(["subject", "garten"], macron, encoding="cp1252")[0], 0)

    def test_fails_closed(self):
        name = "Subject-Attainment-Statistics-National-2025-20260302.csv"
        self.fails(["subject", "physics"], 6, lambda f: f[name][0].__setitem__(0, "Subject name"))
        self.fails(["subject", "physics"], 6, lambda f: f[name][1].pop())
        self.fails(["subject", "physics"], 6, lambda f: f.pop(name))
        self.fails(["subject", "physics"], 6, lambda f: f.__setitem__(name, f[name][:1]))
        self.fails(["subject", "physics"], 6, lambda f: [r.__setitem__(f[name][0].index("Merit Rate"), "n/a") for r in f[name][1:]])
        # Regression: a rate of NaN passed as a number, then crashed while the answer was printed.
        for text in ("NaN", "inf", "-0.1", "72"):
            self.assertIn("cannot read", self.fails(["subject", "physics"], 6, lambda f: [r.__setitem__(f[name][0].index("Merit Rate"), text) for r in f[name][1:]]))
        # Regression: a quote left open in the header line was a traceback.
        with mock.patch.object(cli, "decode", return_value='"Academic Year,Region\n2025,x\n'):
            self.assertIn("damaged", self.fails(["subject", "physics"], 6))
        # A new year page whose files are still last year's must not be passed off as new.
        self.fails(["subject", "physics"], 6, years="2025 2026")
        for error, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.RateLimited("429", retry_after="20"), 4), (cli.nzfetch.FetchError("HTTP 503"), 5)):
            with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=error), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["files", "--json"]), code)


def main() -> int:
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(NceaTests))
    audit = run_contract_test(SKILL_DIR)
    return 0 if audit == 0 and result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
