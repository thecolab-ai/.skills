#!/usr/bin/env python3
"""Deterministic contract test: repository checks plus offline checks on trimmed source files."""
import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
sys.path.insert(0, str(SKILL / "scripts"))

import cli  # noqa: E402
from contract_test import audit_skill  # noqa: E402

FILES = {path.name: path.read_bytes() for path in (SKILL / "tests/fixtures").glob("*.csv")}


class Workforce(unittest.TestCase):
    def run_cli(self, *argv, json_flag=True, drop=(), error=None, **changes):
        files = {**FILES, **{f"{name.replace('_', '-')}.csv": body for name, body in changes.items()}}

        def fetch_text(url, **_):
            if error:
                raise error
            return "".join(f'<a href="/assets/2026/September-Quarterly/{name}">CSV</a>' for name in files if name not in drop)

        out = io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_text", fetch_text), \
                mock.patch.object(cli.nzfetch, "fetch_bytes", lambda url, **_: (files[url.rsplit("/", 1)[-1]], "", url)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main([*argv, *(["--json"] if json_flag else [])])
        return code, json.loads(out.getvalue()) if json_flag else out.getvalue()

    def rows(self, *argv, **kw):
        code, payload = self.run_cli(*argv, **kw)
        self.assertEqual(code, 0, payload)
        return payload["results"]

    def test_headcount_and_changes(self):
        row, = self.rows("headcount", "MBIE")
        self.assertEqual(row["fte"]["2026-09-30"], 5697.3)
        self.assertEqual([(c["from"], c["to"], c["fte"]) for c in row["changes"]],
                         [("2026-06-30", "2026-09-30", -72.71), ("2025-06-30", "2026-06-30", -35.69)])

    def test_percentages_match_the_source_in_both_files(self):
        treasury, = self.rows("headcount", "Treasury")
        acc, = self.rows("headcount", "ACC")
        self.assertEqual([c["percent"] for c in treasury["changes"]], [1.55, -10.34])
        self.assertEqual([c["percent"] for c in acc["changes"]], [1.52, 9.12])

    def test_totals_by_default(self):
        self.assertEqual([r["agency"] for r in self.rows("headcount")],
                         ["TOTAL - Public Service", "TOTAL - BASELINE AGENCIES", "TOTAL - ALL AGENCIES"])
        self.assertEqual({r["agency"] for r in self.rows("headcount", "--history")}, {"Public Service"})

    def test_names_with_lost_macrons_and_short_forms(self):
        self.assertIn("M?ori Language", self.rows("headcount", "Māori Language Commission")[0]["agency"])
        self.assertIn("Te Whatu Ora", self.rows("headcount", "Health NZ")[0]["agency"])
        self.assertEqual(self.rows("pay", "Ministry of Education")[0]["agency"], "Education")
        self.assertEqual(self.rows("pay", "cus")[0]["agency"], "Customs")

    def test_spend_says_how_many_months_it_covers(self):
        code, payload = self.run_cli("contractors", "Health NZ")
        june, september = payload["results"][-2:]
        self.assertEqual((june["months"], june["period_start"], september["months"], september["opex_nzd"]), (12, "2025-07-01", 3, 124856373))
        self.assertIn("not the quarter alone", payload["meta"]["note"])

    def test_start_before_the_figures_is_stated(self):
        rows = self.run_cli("contractors", "Health NZ", "--from", "2018")[1]
        self.assertIn(f"no 2018 figures for 1 of these; the first are: {rows['results'][0]['agency']} {rows['results'][0]['period_end']}", rows["meta"]["note"])
        self.assertNotIn("no 2026 figures", self.run_cli("contractors", "Health NZ", "--from", "2026")[1]["meta"]["note"])

    def test_total_rows_carry_a_warning(self):
        code, payload = self.run_cli("contractors")
        self.assertEqual(payload["results"][-1]["group"], "Total")
        self.assertIn("leave out Public Service departments", payload["meta"]["note"])
        self.assertEqual({r["period_end"] for r in payload["results"]}, {"2026-09-30"})

    def test_pay_and_missing_values(self):
        row, = self.rows("pay", "Customs")
        self.assertEqual((row["average_salary_nzd"], row["gender_pay_gap_percent"], row["as_at"]), (95800, 8.6, "2026-06-30"))
        self.assertIsNone(self.rows("pay", "MCERT")[0]["average_salary_nzd"])
        self.assertIn("average salary nzd: not published", self.run_cli("pay", "MCERT", json_flag=False)[1])

    def test_occupations(self):
        policy = next(r for r in self.rows("occupations") if r["occupation"] == "Policy Analyst")
        self.assertEqual((policy["average_salary_nzd"], policy["headcount"]), (126700, 3758))

    def test_unknown_input_is_an_error(self):
        for argv in (("headcount", "Narnia"), ("contractors", "Narnia"), ("pay", "Health NZ"), ("pay", "--year", "1999"), ("contractors", "--from", "2030"),
                     ("headcount", "ACC", "--all"), ("pay", "Customs", "--year", "2026", "--all-years"), ()):
            code, payload = self.run_cli(*argv)
            self.assertEqual((code, payload["results"]), (2, []), argv)
        self.assertIn("Customs", self.run_cli("pay", "Narnia")[1]["error"]["message"])

    def test_changed_files_fail_closed(self):
        dept, spend = FILES["Departmental-FTE-changes.csv"], FILES["CC-agency-quarterly.csv"]
        for argv, changes in ((("headcount",), {"Departmental_FTE_changes": dept.replace(b"FTEs as at", b"Staff at")}),
                              (("headcount",), {"Departmental_FTE_changes": dept[:dept.index(b"TOTAL")]}),
                              (("headcount",), {"Departmental_FTE_changes": dept.replace(b"5697.3", b"about 5,700")}),
                              (("contractors",), {"CC_agency_quarterly": spend.replace(b"OPEX", b"SPEND")}),
                              (("contractors",), {"CC_agency_quarterly": spend.replace(b"30/09/2026", b"31/08/2026")}),
                              (("contractors",), {"CC_agency_quarterly": spend + spend.splitlines(keepends=True)[-1]}),
                              (("occupations",), {"Data_Drilldown_Occupation": b"<html>Not found</html>"})):
            code, payload = self.run_cli(*argv, **changes)
            self.assertEqual((code, payload["results"]), (6, []), changes.keys())
        self.assertEqual(self.run_cli("contractors", drop=("CC-agency-quarterly.csv",))[0], 6)

    def test_different_file_dates_are_stated(self):
        old = FILES["Crown-entity-FTE-changes.csv"].replace(b"30 September 2026", b"31 March 2026")
        self.assertIn("different dates", self.run_cli("headcount", Crown_entity_FTE_changes=old)[1]["meta"]["note"])

    def test_blocked_and_down(self):
        self.assertEqual(self.run_cli("pay", error=cli.nzfetch.Blocked("403"))[0], 4)
        self.assertEqual(self.run_cli("pay", error=cli.nzfetch.FetchError("down"))[0], 5)


def main() -> int:
    result = audit_skill(SKILL)
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Workforce))
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + outcome.testsRun
    result["checks"].append("workforce_fixtures")
    result["errors"].extend(f"{case.id()}: {trace.strip().splitlines()[-1]}" for case, trace in outcome.failures + outcome.errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
