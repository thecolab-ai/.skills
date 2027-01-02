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


LINKS = (FIXTURES / "links.html").read_bytes()
FILES = {"Workload.csv": "workload.csv", "Job-Satisfaction.csv": "job-satisfaction.csv", "Bullying-or-harassment-reporting.csv": "reporting.csv", "Maori-Crown-capabilityin.csv": "maori-crown.csv",
         "Bullying-and-discrimination-by-grouping.csv": "grouping.csv", "Intention.csv": "intention.csv", "Use-of-technology.csv": "technology.csv", "Resolution-of-bullying-and-harassment.csv": "resolution.csv"}


class StaffCensus(unittest.TestCase):
    def ask(self, *argv, change=lambda body: body, links=LINKS, error=None, json_flag=True):
        def fetch(url):
            if error:
                raise error
            name = url.rsplit("/", 1)[-1]
            return change((FIXTURES / FILES[name]).read_bytes()) if name.endswith(".csv") else links
        return run_cli(fetch, *argv, json_flag=json_flag)

    def rows(self, *argv, **kw):
        code, payload = self.ask(*argv, **kw)
        self.assertEqual(code, 0, payload)
        self.assertNotIn("status", payload)
        return payload["results"]

    def test_one_agency(self):
        rows = self.rows("results", "workload", "--agency", "treasury")
        self.assertEqual(len(rows), 5)
        self.assertIn({"year": 2025, "agency": "The Treasury", "question": "What best describes your current workload?", "response": "Well above capacity - too much work", "proportion": 0.204793, "percent": 20.5}, rows)
        self.assertAlmostEqual(sum(r["proportion"] for r in rows), 1, places=4)

    def test_whole_public_service_is_the_default(self):
        code, payload = self.ask("results", "job satisfaction")
        self.assertEqual(payload["meta"]["agency"], "All - Public Service")
        self.assertEqual({(r["year"], r["response"]): r["percent"] for r in payload["results"]}[2025, "Very Satisfied or Satisfied"], 62.4)
        self.assertEqual(payload["meta"]["years_in_file"], [2021, 2025])

    def test_all_agencies_highest_first(self):
        rows = [r for r in self.rows("results", "workload", "--agency", "all", "--find", "well above")]
        self.assertEqual([r["agency"] for r in rows], ["All - Public Service", "Serious Fraud Office", "The Treasury"])

    def test_zero_that_hides_a_number_is_not_zero(self):
        code, payload = self.ask("results", "Bullying or harassment – reporting", "--agency", "Social Investment Agency")
        self.assertTrue(payload["results"])
        for row in payload["results"]:
            self.assertEqual((row["proportion"], row["percent"]), (None, None))
            self.assertIn("too few", row["missing"])
        self.assertIn("may", payload["meta"]["missing_results"])
        self.assertIn("bullied or harassed", payload["meta"]["asked_of"])
        self.assertEqual(len(payload["results"]), len({r["response"] for r in payload["results"]}))  # the file repeats a row

    def test_real_zero_stays(self):
        rows = self.rows("results", "workload", "--agency", "serious fraud", "--find", "well below")
        self.assertEqual((rows[0]["proportion"], "missing" in rows[0]), (0, False))
        rows = self.rows("results", "AI use", "--agency", "serious fraud", "--find", "weekly")
        self.assertEqual((rows[0]["proportion"], "missing" in rows[0]), (0, False))

    def test_blank_is_missing(self):
        rows = self.rows("results", "intention", "--agency", "cancer control", "--year", "2025", "--find", "secondment")
        self.assertEqual((rows[0]["proportion"], rows[0]["missing"]), (None, "blank in the file"))

    def test_lost_macrons_are_put_back(self):
        rows = self.rows("results", "crown capability", "--agency", "puni kokiri")
        self.assertEqual(rows[0]["agency"], "Ministry of Māori Development-Te Puni Kōkiri")
        self.assertFalse([r for r in rows if "?" in r["question"]])

    def test_groups_and_two_part_questions(self):
        rows = self.rows("results", "by grouping")
        self.assertIn({"year": 2025, "group": "Overall", "question": "Bullied or Harassed", "response": "Yes", "proportion": 0.121, "percent": 12.1}, rows)
        self.assertEqual(self.ask("results", "by grouping", "--agency", "treasury")[0], 2)
        self.assertEqual({r["among"] for r in self.rows("results", "resolution")}, {"Experienced bullying or harassment: Yes", "Experienced bullying or harassment: No"})

    def test_topic_by_what_it_covers(self):
        self.assertEqual(self.ask("results", "overloaded")[1]["meta"]["topic"], "Workload")

    def test_topic_list_names_missing_files(self):
        code, payload = self.ask("topics")
        self.assertIn("Workload", [r["topic"] for r in payload["results"]])
        self.assertTrue(payload["meta"]["partial"])
        self.assertIn("Pay satisfaction", [r["topic"] for r in payload["meta"]["skipped"]])

    def test_wrong_download_redirect(self):
        with mock.patch.object(nzfetch, "fetch_bytes", return_value=(b"", "", cli.SITE)) as fetch:
            cli.base.get_bytes(cli.SITE, cli.HOSTS, gap=0)
            self.assertTrue(fetch.call_args.kwargs.get("same_page"))

    def test_missing_catalogue_is_not_empty(self):
        self.assertEqual(self.ask("topics", links=b"<html>Service unavailable</html>")[0], 6)

    def test_grouping_with_explicit_year(self):
        def dated(body):
            return b"SurveyDate,Grouping,Measure,Proportion\n2021,Overall,Bullied or Harassed,0.12\n"
        self.assertEqual(self.rows("results", "by grouping", change=dated)[0]["year"], 2021)

    def test_no_match(self):
        code, payload = self.ask("results", "workload", "--find", "unicorn")
        self.assertEqual((code, payload["results"]), (0, []))
        self.assertIn("current workload", payload["meta"]["no_match"])

    def test_one_odd_row_is_named(self):
        payload = self.ask("results", "workload", "--agency", "treasury", change=lambda b: b.replace(b"0.204793", b"n/a"))[1]
        self.assertEqual((len(payload["results"]), payload["meta"]["skipped_count"], payload["meta"]["skipped"][0]["agency"]), (4, 1, "The Treasury"))

    def test_bad_questions(self):
        for argv in (("results", "happiness of cats"), ("results", "bullying"), ("results", "workload", "--agency", "ministry of magic"), ("results", "workload", "--agency", " "), ("results", "workload", "--year", "2021"),
                     ("results", "workload", "--find", "!"), ("results", "!"), ("results",), ()):
            code, payload = self.ask(*argv)
            self.assertEqual((code, payload["results"]), (2, []), argv)

    def test_changed_source(self):
        for kw in ({"links": b"<html>hello</html>"}, {"change": lambda b: b"<html>hello</html>"}, {"change": lambda b: b.replace(b'"Proportion"', b'"Share"')}, {"change": lambda b: b.split(b"\n")[0]}, {"change": lambda b: b""}):
            code, payload = self.ask("results", "workload", **kw)
            self.assertEqual((code, payload["results"]), (6, []))

    def test_blocked_and_down(self):
        self.assertEqual(self.ask("results", "workload", error=nzfetch.Blocked("403"))[0], 4)
        self.assertEqual(self.ask("results", "workload", error=nzfetch.FetchError("HTTP 503"))[0], 5)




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
