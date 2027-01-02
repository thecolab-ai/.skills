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


PAGE = (FIXTURES / "calendar.html").read_text(encoding="utf-8")


class ReleaseCalendar(unittest.TestCase):
    def ask(self, *argv, page=PAGE, today="2026-12-30", error=None, json_flag=True):
        def fetch(_url):
            if error:
                raise error
            return page.encode()
        now = cli.datetime.fromisoformat(today + "T09:00:00").replace(tzinfo=cli.base.nztime.NZ)
        with mock.patch.object(cli.base.nztime, "now", lambda: now):
            return run_cli(fetch, *argv, json_flag=json_flag)

    def rows(self, *argv, **kw):
        code, payload = self.ask(*argv, **kw)
        self.assertEqual(code, 0, payload)
        self.assertNotIn("status", payload)
        return payload["results"]

    def test_whole_calendar(self):
        rows = self.rows("next")
        self.assertEqual([r["date"] for r in rows], ["2027-01-28", "2027-02-18", "2027-03-11", "2027-03-11", "2027-03-11", "2027-04-29", "2027-05-20", "2027-06-10"])
        self.assertEqual((rows[0]["date_as_printed"], rows[0]["provisional"]), ("Thursday 28 January", True))

    def test_words(self):
        for words in (("oia",), ("OIA", "statistics"), ("compliance",)):
            self.assertEqual([r["date"] for r in self.rows("next", *words)], ["2027-03-11"], words)
        self.assertEqual(len(self.rows("next", "contractor")), 2)
        self.assertEqual(len(self.rows("list", "kiwis count")), 2)

    def test_no_match_lists_what_there_is(self):
        code, payload = self.ask("next", "gdp")
        self.assertEqual((code, payload["results"]), (0, []))
        self.assertIn("Kiwis Count", payload["meta"]["no_match"])

    def test_past_dates(self):
        self.assertEqual(len(self.rows("next", today="2027-03-11")), 6)
        self.assertEqual(len(self.rows("next", today="2027-03-12")), 3)
        self.assertEqual(len(self.rows("list", today="2027-03-12")), 8)
        code, payload = self.ask("next", today="2027-07-01")
        self.assertEqual((code, payload["results"]), (0, []))
        self.assertIn("runs to 2027-06-10", payload["meta"]["none_to_come"])

    def test_heading_that_crosses_a_year(self):
        page = PAGE.replace("January 2027 – June 2027", "October 2026 – June 2027").replace("Thursday 28 January", "Thursday 29 October")
        self.assertEqual(self.rows("next", page=page, today="2026-09-01")[0]["date"], "2026-10-29")
        self.assertEqual(cli.span("Public Service data releases from July – December 2027")[0], (2027, 7))
        self.assertEqual(cli.span("releases from November 2026 to January 2027"), [(2026, 11), (2026, 12), (2027, 1)])

    def test_dates_that_cannot_be_trusted_are_left_out_not_guessed(self):
        row = self.rows("next", "oia", page=PAGE.replace("Thursday 11 March", "Friday 11 March"))[0]
        self.assertEqual((row["date"], row["date_as_printed"]), (None, "Friday 11 March"))
        self.assertIn("do not agree", row["date_problem"])
        row = self.rows("next", "oia", page=PAGE.replace("Thursday 11 March", "To be confirmed"))[0]
        self.assertEqual((row["date"], row["date_problem"]), (None, "the calendar gives no exact day"))

    def test_outside_heading_not_assigned_a_year(self):
        for printed in ("Thursday 1 July", "Thursday 12 March 2026"):
            row, = self.rows("list", "oia", page=PAGE.replace("Thursday 11 March", printed))
            self.assertIsNone(row["date"])
            self.assertIn("outside", row["date_problem"])

    def test_missing_page_date(self):
        meta = self.ask("list", page=PAGE.replace("15 December 2026", ""))[1]["meta"]
        self.assertNotIn("latest_data", meta)

    def test_incomplete_page(self):
        for page in (PAGE.split("</body>")[0], PAGE.replace("</body>", '<a rel="next" href="?page=2">Next</a></body>')):
            self.assertEqual(self.ask("list", page=page)[0], 6)

    def test_page_date(self):
        self.assertEqual(self.ask("next")[1]["meta"]["page_updated"], "2026-12-15")

    def test_one_odd_row_is_named(self):
        page = PAGE.replace("<td>\n<p>Thursday 18 February</p>\n</td>", "", 1)
        self.assertNotEqual(page, PAGE)
        payload = self.ask("next", page=page)[1]
        self.assertEqual((len(payload["results"]), payload["meta"]["skipped_count"]), (7, 1))
        self.assertIn("Labour Cost Index", payload["meta"]["skipped"][0]["row"])

    def test_bad_questions(self):
        for argv in (("next", "!"), ("next", " "), ("soon",), ()):
            code, payload = self.ask(*argv)
            self.assertEqual((code, payload["results"]), (2, []), argv)

    def test_changed_source(self):
        for page in ("<html>hello</html>", PAGE.replace("January 2027 – June 2027", "the next six months"), PAGE.replace("Provisional publication date", "When")):
            code, payload = self.ask("next", page=page)
            self.assertEqual((code, payload["results"]), (6, []))

    def test_blocked_and_down(self):
        self.assertEqual(self.ask("next", error=nzfetch.Blocked("403"))[0], 4)
        self.assertEqual(self.ask("next", error=nzfetch.FetchError("HTTP 503"))[0], 5)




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
