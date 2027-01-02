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

FIXTURES = SKILL / "tests/fixtures"
nzfetch = cli.base.nzfetch


def run_cli(fetch, *argv, json_flag=True):
    """Run a command with every request answered by fetch(url), which returns bytes or raises."""
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(nzfetch, "fetch_text", lambda url, **_: fetch(url).decode("utf-8")), \
            mock.patch.object(nzfetch, "fetch_bytes", lambda url, **_: (fetch(url), "", url)), \
            mock.patch.object(cli.base, "pace", lambda *_: None), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([*argv, *(["--json"] if json_flag else [])])
    return code, json.loads(out.getvalue()) if json_flag else out.getvalue() + err.getvalue()


FILES = {"Redundancy-by-agency": "redundancy.csv", "PerfPay": "payments.csv", "Ocppn": "occupations.csv", "Total-Salary-Cost.csv": "salary.csv", "100k-plus": "over-100k.csv"}
PAGE = (FIXTURES / "page.html").read_bytes()


class WorkforceCosts(unittest.TestCase):
    def ask(self, *argv, page=PAGE, change=None, whole=None, error=None, json_flag=True):
        def fetch(url):
            if error:
                raise error
            for part, name in FILES.items():
                if part in url:
                    body = (FIXTURES / name).read_bytes() if whole is None else whole
                    if change:
                        self.assertIn(change[0].encode(), body)
                        body = body.replace(change[0].encode(), change[1].encode())
                    return body
            return page
        return run_cli(fetch, *argv, json_flag=json_flag)

    def rows(self, *argv, **kw):
        code, payload = self.ask(*argv, **kw)
        self.assertEqual(code, 0, payload)
        self.assertNotIn("status", payload)
        return payload["results"]

    def test_redundancies_for_a_department(self):
        for name in ("MSD", "Social Development", "Ministry of Social Development", "the ministry of social development"):
            self.assertEqual(self.rows("redundancies", name, "--year", "2026"), [{"department": "Social Development", "june_year": 2026, "redundancies": 86}], name)
        self.assertEqual(self.rows("redundancies", "Ministry of Business, Innovation and Employment", "--year", "2025")[0]["redundancies"], 102)
        self.assertEqual(self.rows("redundancies", "te puni kokiri", "--year", "2026")[0]["redundancies"], 28)
        self.assertEqual(self.rows("redundancies", "Department of Conservation", "--year", "2026")[0]["redundancies"], 68)

    def test_all_departments_end_with_the_total(self):
        rows = self.rows("redundancies")
        self.assertEqual(rows[-1], {"department": "Public Service", "june_year": 2026, "redundancies": 597})
        self.assertEqual(sum(r["redundancies"] or 0 for r in rows[:-1]), 597)

    def test_blank_is_not_zero_and_zero_is_kept(self):
        code, payload = self.ask("redundancies", "MCERT")
        self.assertEqual((code, payload["results"][0]["redundancies"]), (0, None))
        self.assertIn("Do not read it as zero", payload["meta"]["blank"])
        self.assertEqual(self.rows("redundancies", "Serious Fraud Office", "--year", "2026")[0]["redundancies"], 0)

    def test_department_that_had_gone_is_not_zero(self):
        code, payload = self.ask("redundancies", "Child, Youth and Family", "--year", "2026")
        self.assertEqual((code, payload["results"]), (0, []))
        self.assertIn("does not mean", payload["meta"]["not_listed"])

    def test_payments(self):
        row, = self.rows("payments", "--year", "2026")
        self.assertEqual((row["redundancy_cost_nzd"], row["average_redundancy_nzd"], row["staff_given_performance_pay"], row["staff_given_performance_pay_percent"]),
                         (36469900, 61100, 173, 0.27))
        rows = self.rows("payments")
        self.assertEqual((rows[0]["june_year"], rows[0]["average_performance_pay_nzd"], rows[0]["in_kiwisaver_percent"]), (2000, None, None))
        self.assertEqual(next(r for r in rows if r["june_year"] == 2025)["staff_given_performance_pay_percent"], 0.01)

    def test_salary_cost(self):
        self.assertEqual(self.rows("salary-cost")[-1], {"june_year": 2026, "occupation": "All", "salary_cost_nzd": 6725945900})
        rows = self.rows("salary-cost", "--year", "2026")
        self.assertEqual((len(rows), rows[0]["occupation"], rows[0]["salary_cost_nzd"]), (11, "Managers", 1288269500))
        self.assertEqual(self.rows("salary-cost", "--occupation", "managers")[-1]["average_base_salary_nzd"], 168800)

    def test_over_100k(self):
        code, payload = self.ask("over-100k")
        self.assertEqual((payload["meta"]["all_bands_total"], payload["results"][0]["from_nzd"], payload["results"][-1]["band"]), (31668, 100000, "$400,000+"))
        self.assertEqual(self.ask("over-100k", "--year", "2025")[1]["meta"]["all_bands_total"], 31323)

    def test_incomplete_pay_bands_have_no_total(self):
        for change in (("$400,000+", "Top"), ("$390,000 - $399,999", "$400,000+")):
            code, payload = self.ask("over-100k", change=change)
            self.assertEqual(code, 0)
            self.assertIsNone(payload["meta"]["all_bands_total"])
            self.assertIn("incomplete", payload["meta"]["note"])

    def test_wrong_download_redirect(self):
        with mock.patch.object(nzfetch, "fetch_bytes", return_value=(b"", "", cli.PAGE)) as fetch:
            cli.base.get_bytes(cli.PAGE, cli.HOSTS, gap=0)
            self.assertTrue(fetch.call_args.kwargs.get("same_page"))

    def test_crown(self):
        rows = self.rows("crown")
        self.assertEqual((len(rows), rows[-1]), (6, {"june_year": 2026, "core_crown_nzd_million": 11620, "total_crown_nzd_million": 40371}))

    def test_bad_questions(self):
        for argv in (("redundancies", "Hogwarts"), ("redundancies", "!"), ("redundancies", "--year", "1999"), ("redundancies", "--year", "0"), ("payments", "--year", "2030"),
                     ("salary-cost", "--occupation", "wizards"), ("salary-cost", "--occupation", "workers"), ("salary-cost", "--occupation", "managers", "--year", "2026"),
                     ("over-100k", "--year", "2010"), ("redundancies", " "), ()):
            code, payload = self.ask(*argv)
            self.assertEqual((code, payload["results"]), (2, []), argv)

    def test_one_odd_row_is_named(self):
        code, payload = self.ask("redundancies", "--year", "2026", change=('86,"Social Development"', '"<6","Social Development"'))
        self.assertEqual((code, payload["meta"]["skipped_count"], len(payload["results"])), (0, 1, 40))
        self.assertIn("Social Development", payload["meta"]["skipped"][0]["row"])
        self.assertEqual(self.ask("over-100k", change=("$400,000+", "Top"))[1]["meta"]["skipped_count"], 2)

    def test_changed_source(self):
        for argv in (("redundancies",), ("payments",), ("salary-cost",), ("salary-cost", "--year", "2026"), ("over-100k",)):
            self.assertEqual(self.ask(*argv, whole=b"<html>oops</html>")[0], 6, argv)
            self.assertEqual(self.ask(*argv, page=b"<html></html>")[0], 6, argv)
        self.assertEqual(self.ask("crown", page=PAGE.replace(b"Total Crown", b"All"))[0], 6)
        self.assertEqual(self.ask("redundancies", change=('"Public Service"', '"Everyone"'))[0], 6)

    def test_blocked_and_down(self):
        self.assertEqual(self.ask("crown", error=nzfetch.Blocked("403"))[0], 4)
        self.assertEqual(self.ask("redundancies", error=nzfetch.FetchError("HTTP 503"))[0], 5)




def main() -> int:
    result = audit_skill(SKILL)
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + outcome.testsRun
    result["checks"].append("source_fixtures")
    result["errors"].extend(f"{case.id()}: {trace.strip().splitlines()[-1]}" for case, trace in outcome.failures + outcome.errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
