#!/usr/bin/env python3
"""Deterministic contract test: repository checks plus offline page and command checks."""
import contextlib
import io
import json
import re
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
sys.path.insert(0, str(SKILL / "scripts"))

import cli  # noqa: E402
from contract_test import audit_skill  # noqa: E402

TODAY = date(2026, 12, 22)
IRD = dict(re.findall(r'<article id="([\w-]+)">(.*?)</article>',
                      (SKILL / "tests/fixtures/ird-pages.html").read_text(encoding="utf-8"), re.S))


def table(*rows):
    return "<table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"


# Employment New Zealand pages are not openly licensed, so these copy their layout with made-up rows.
def wage_page(start="1 April 2026", adult="$23.95"):
    head = ("Type of minimum wage", "Per hour", "8-hour-day", "40-hour week", "80-hour fortnight")
    return f"<p>The wage rates shown below are effective from {start}.</p>" + table(
        head, ("Adult", adult, "$1", "$1", "$1"), ("Starting-out", "$19.16", "$1", "$1", "$1"),
        ("Training", "$19.16", "$1", "$1", "$1"))


def wage_history(first=2025):
    rows = [(f"1 April {y}", f"${y - 2000}.00", f"${y - 2010}.00", f"${y - 2010}.00") for y in range(first, 2013, -1)]
    old = [(f"1 April {y}", f"${y - 2000}.00", "$5.00", "$3.00" if y > 2003 else "") for y in range(2013, 2000, -1)]
    return table(("In force from:", "Adult", "Starting-out", "Training"), *rows, ("1 May 2013", "n/c", "$11.00", "n/c")) + table(
        ("In force from:", "Adult", "Youth", "Training"), *old)


NATIONAL = [("New Year's Day", "1 January", "Friday 1 January"), ("Day after New Year's Day", "2 January", "Saturday 2 Jan or Monday 4 January"),
            ("ANZAC Day", "25 April", "Saturday 25 April or Monday 26 April"), *[(f"Holiday {n}", "Varies", "Monday 7 June") for n in range(8)]]
REGIONAL = [("Auckland", "29 January", "Monday 1 February"), ("Hawke's Bay", "1 November", "Friday 22 October"),
            *[(f"Province {n}", "1 May", "Monday 3 May") for n in range(10)]]


def holiday_page(year=2027, national=NATIONAL, heading=True):
    title = f'<v-accordion title="{year} public holiday and anniversary dates">' if heading else ""
    return title + table(("Holiday", "Actual Date", "Observed date"), *national) + "<p></p>" + table(
        ("Province", "Actual date", "Observed date"), *REGIONAL)


def site(**changes):
    pages = {cli.WAGE: wage_page(), cli.WAGE_OLD: wage_history(), cli.HOLIDAYS: holiday_page(),
             cli.HOLIDAYS_OLD: holiday_page(2021), cli.TAX: IRD["tax"], cli.LEVY: IRD["levy"],
             cli.SAVER_CHANGES: IRD["saver-changes"], cli.LOAN_INTEREST: IRD["loan-interest"],
             cli.LOAN_REPAY: IRD["loan-repay"], cli.KILOMETRES + "2025-2026": IRD["kilometres"],
             **dict(zip(cli.SAVER_PAGES, (IRD[f"saver-{n}"] for n in ("employee", "employer", "reduction", "government"))))}
    pages.update({getattr(cli, key): value for key, value in changes.items()})
    return pages


class PayRules(unittest.TestCase):
    def run_cli(self, *argv, today=TODAY, json_flag=True, **changes):
        pages = site(**changes)

        def fetch_text(url, **_):
            value = pages.get(url, cli.nzfetch.FetchError(f"HTTP 404 from {url}"))
            if isinstance(value, Exception):
                raise value
            return value

        out = io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_text", fetch_text), mock.patch.object(cli, "nz_today", lambda: today), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main([*argv, *(["--json"] if json_flag else [])])
        return code, json.loads(out.getvalue()) if json_flag else out.getvalue()

    def one(self, *argv, **kw):
        code, payload = self.run_cli(*argv, **kw)
        self.assertEqual(code, 0, payload)
        return payload["results"][0]

    def test_minimum_wage_now_and_then(self):
        now = self.one("minimum-wage")
        self.assertEqual((now["rates"]["Adult"], now["effective_from"], now["effective_to"]), (23.95, "2026-04-01", None))
        then = self.one("minimum-wage", "--date", "2019-06-01")
        self.assertEqual((then["rates"]["Adult"], then["effective_to"]), (19.0, "2020-03-31"))

    def test_no_change_cells_keep_the_earlier_rate(self):
        row = self.one("minimum-wage", "--date", "2013-07-01")
        self.assertEqual(row["rates"], {"Starting-out": 11.0, "Adult": 13.0, "Training": 3.0})

    def test_unknown_future_rates_are_not_published(self):
        for command, day in (("minimum-wage", "2027-04-01"), ("tax-brackets", "2027-04-01"), ("earners-levy", "2028-04-01"),
                             ("kiwisaver", "2029-04-01"), ("student-loan", "2027-04-01")):
            with self.subTest(command=command):
                row = self.one(command, "--date", day)
                self.assertEqual(row["status"], "not published")
                self.assertNotIn("rate_percent", row)
        self.assertEqual(self.one("vehicle-rates", "--year", "2027")["status"], "not published")
        old = self.one("vehicle-rates", "--year", "2015")
        self.assertEqual(old["status"], "not found")
        self.assertIn("another address", old["note"])
        self.assertEqual(self.one("public-holidays", "--year", "2028")["status"], "not published")

    def test_page_not_updated_after_a_yearly_review_is_not_current(self):
        self.assertEqual(self.one("minimum-wage", today=date(2027, 4, 2))["status"], "not published")

    def test_missing_year_between_wage_pages_stays_a_gap(self):
        row = self.one("minimum-wage", "--date", "2026-06-01", today=date(2027, 6, 1), WAGE=wage_page("1 April 2027"))
        self.assertEqual(row["status"], "not on this page")

    def test_published_future_rates_are_returned(self):
        self.assertEqual(self.one("earners-levy", "--date", "2027-06-01")["rate_percent"], 1.83)
        self.assertEqual(self.one("kiwisaver", "--date", "2028-04-01")["default_employee_rate_percent"], 4.0)

    def test_current_tax_and_levy(self):
        tax = self.one("tax-brackets")
        self.assertEqual([b["rate_percent"] for b in tax["brackets"]], [10.5, 17.5, 30.0, 33.0, 39.0])
        self.assertEqual(tax["secondary_tax_codes"][1]["code"], "S")
        self.assertNotIn("secondary_tax_codes", self.one("tax-brackets", "--date", "2024-06-01"))
        levy = self.one("earners-levy")
        self.assertEqual((levy["rate_percent"], levy["maximum_earnings"]), (1.75, 156641.0))

    def test_kiwisaver_now(self):
        row = self.one("kiwisaver")
        self.assertEqual((row["default_employee_rate_percent"], row["effective_to"]), (3.5, "2028-03-31"))
        self.assertEqual(row["as_published_now"]["government_contribution"]["maximum_nzd"], 260.72)

    def test_kiwisaver_pages_that_disagree_fail(self):
        with mock.patch.dict(IRD, {"saver-employee": IRD["saver-employee"].replace("3.5%", "4%", 1)}):
            self.assertEqual(self.run_cli("kiwisaver")[0], 6)

    def test_student_loan_threshold_keeps_its_own_tax_year(self):
        _, payload = self.run_cli("student-loan")
        interest, repay = payload["results"]
        self.assertEqual((interest["tax_year"], interest["overseas_based_interest_percent"]), (2027, 5.6))
        self.assertEqual((repay["status"], repay["latest_published"]["annual_threshold"]), ("not published", 24128))
        self.assertEqual(self.run_cli("student-loan", "--date", "2025-12-01")[1]["results"][1]["annual_threshold"], 24128)

    def test_vehicle_rates_find_the_newest_year(self):
        row = self.one("vehicle-rates")
        self.assertEqual((row["income_year"], row["rates"][2]), ("2025-2026", {"vehicle_type": "Petrol hybrid", "tier_1": 0.9, "tier_2": 0.24}))

    def test_holiday_dates_and_source_mistake(self):
        rows = self.run_cli("public-holidays", "--year", "2027", "--region", "hawkes bay")[1]["results"]
        self.assertEqual([r["name"] for r in rows if r["scope"] == "regional"], ["Hawke's Bay Anniversary Day"])
        anzac = next(r for r in rows if r["name"] == "ANZAC Day")
        self.assertEqual(anzac["observed_dates"], ["2027-04-25", "2027-04-26"])
        self.assertIn("is a Sunday", anzac["source_error"])

    def test_holiday_by_date(self):
        self.assertEqual(self.one("public-holidays", "--date", "2027-01-04")["name"], "Day after New Year's Day")
        self.assertEqual(self.one("public-holidays", "--date", "2027-01-05")["status"], "no holiday listed")
        payload = self.run_cli("public-holidays", "--date", "2027-01-05")[1]
        self.assertIn("unintentional errors", payload["meta"]["disclaimer"])

    def test_older_years_use_the_previous_page(self):
        self.assertIn("previous-years", self.run_cli("public-holidays", "--year", "2021", HOLIDAYS_OLD=holiday_page(2021))[1]["meta"]["source_url"])

    def test_bad_input_is_an_error(self):
        for argv in (("public-holidays", "--region", "Narnia"), ("minimum-wage", "--date", "2026-13-01"), ("tax-brackets", "--all", "--date", "2026-01-01"),
                     ("vehicle-rates", "--year", "26"), ("public-holidays", "--year", "2027", "--date", "2027-01-01"), ()):
            with self.subTest(argv=argv):
                self.assertEqual(self.run_cli(*argv)[0], 2)

    def test_changed_pages_fail_closed(self):
        cases = [("minimum-wage", {"WAGE": wage_page(start="soon")}), ("minimum-wage", {"WAGE": wage_page(adult="TBC")}),
                 ("minimum-wage", {"WAGE_OLD": "<p>moved</p>"}), ("tax-brackets", {"TAX": IRD["tax"].replace("$53,501 - ", "$60,000 - ", 1)}),
                 ("tax-brackets", {"TAX": IRD["tax"].replace("From 1 April 2025<", "Rates<")}), ("earners-levy", {"LEVY": IRD["levy"].replace("(1.75%)", "(1.57%)")}),
                 ("kiwisaver", {"SAVER_CHANGES": "<p>KiwiSaver is changing.</p>"}), ("student-loan", {"LOAN_INTEREST": ""}),
                 ("public-holidays", {"HOLIDAYS": holiday_page(heading=False)}), ("public-holidays", {"HOLIDAYS": holiday_page(national=NATIONAL[:3])})]
        for command, change in cases:
            with self.subTest(command=command, change=next(iter(change))):
                code, payload = self.run_cli(command, **change)
                self.assertEqual((code, payload["results"]), (6, []))

    def test_blocked_and_down_are_errors(self):
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("HTTP 500 from x"), 5)):
            self.assertEqual(self.run_cli("minimum-wage", WAGE_OLD=error)[0], expected)

    def test_plain_output_names_source_and_dates(self):
        _, text = self.run_cli("minimum-wage", json_flag=False)
        self.assertIn("effective_from: 2026-04-01", text)
        self.assertIn(cli.WAGE, text)


def main() -> int:
    result = audit_skill(SKILL)
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(PayRules))
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + outcome.testsRun
    result["checks"].append("pay_rules_fixtures")
    result["errors"].extend(f"{case.id()}: {trace.strip().splitlines()[-1]}" for case, trace in outcome.failures + outcome.errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
