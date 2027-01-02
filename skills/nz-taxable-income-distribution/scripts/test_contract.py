#!/usr/bin/env python3
"""Deterministic contract test: repository checks plus offline checks on trimmed source files."""
import contextlib
import io
import json
import sys
import unittest
import zipfile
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


SEARCH = json.loads((FIXTURES / "search-results.json").read_text(encoding="utf-8"))
BOOK = (FIXTURES / "income-distribution.xlsx").read_bytes()


def page(results) -> bytes:
    return ("<script>app.render_search_results(x, {\n results: " + json.dumps(results) + ",\n more: 1});</script>").encode()


def altered(find: bytes, replace: bytes, part: str = "xl/worksheets/sheet3.xml") -> bytes:
    """The fixture workbook with one piece of one part changed."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(BOOK)) as old, zipfile.ZipFile(out, "w") as new:
        for name in old.namelist():
            body = old.read(name)
            if name == part:
                assert find in body, find
                body = body.replace(find, replace)
            new.writestr(name, body)
    return out.getvalue()


class TaxBands(unittest.TestCase):
    def ask(self, *argv, results=SEARCH, book=BOOK, error=None, json_flag=True):
        def fetch(url):
            if error:
                raise error
            return page(results) if "/search/" in url else book
        return run_cli(fetch, *argv, json_flag=json_flag)

    def rows(self, *argv, **kw):
        code, payload = self.ask(*argv, **kw)
        self.assertEqual(code, 0, payload)
        self.assertNotIn("status", payload)
        return payload["results"]

    def test_published_figures(self):
        row, = self.rows("bands", "--income", "$99,500")
        self.assertEqual(row, {"band": "$99,001 - $100,000", "people": 15750, "taxable_income_nzd_million": 1567.71, "tax_nzd_million": 374.297309})
        top, = self.rows("bands", "--grouped", "--from", "300001")
        self.assertEqual((top["people"], top["tax_nzd_million"]), (38840, 7540.380415))

    def test_provenance(self):
        meta = self.ask("bands")[1]["meta"]
        self.assertEqual((meta["latest_data"], meta["licence"], meta["all_taxpayers"]["people"]), ("2024-03-31", "CC BY 4.0", 4693920))
        self.assertIn("newer figures may exist", meta["next_release"])
        self.assertNotIn("partial", meta)

    def test_each_year_uses_its_own_labels(self):
        self.assertEqual(self.rows("bands", "--year", "2001")[1]["band"], "$1 - $1,000")
        old, = self.rows("bands", "--year", "2018", "--income", "2000000")
        self.assertEqual((old["band"], old["people"]), ("Over $300,000", 21970))
        self.assertEqual(self.rows("bands", "--income", "2000000")[0]["people"], 2690)

    def test_income_edges(self):
        for income, band in (("0", "nil"), ("100", "$0.01 - $100"), ("100.50", "$101 - $1,000"), ("50000", "$49,001 - $50,000"), ("50001", "$50,000 - $51,000")):
            self.assertEqual(self.rows("bands", "--income", income)[0]["band"], band)

    def test_percentiles(self):
        rows = {r["group"]: r for r in self.rows("percentiles")}
        self.assertEqual(len(rows), 20)
        self.assertEqual((rows["decile 9"]["highest_income_in_group_nzd"], rows["percentile 99"]["highest_income_in_group_nzd"]), (119404, 277493))
        self.assertIsNone(rows["percentile 100"]["highest_income_in_group_nzd"])

    def test_ages(self):
        rows = self.rows("ages", "--year", "2019")
        self.assertEqual((rows[0]["age"], rows[0]["people"], rows[-1]["people"], len(rows)), ("Under 15", 217240, 4239750, 16))
        self.assertEqual(self.rows("age-bands", "--income", "250000")[0]["people_by_age"]["50-54"], 25760)
        grouped = self.rows("age-bands", "--grouped")
        self.assertEqual((grouped[0]["band"], grouped[0]["people_by_age"]["Under 15"], grouped[-1]["band"]), ("nil", 2060, "All"))

    def test_years(self):
        self.assertEqual([(r["tax_year"], r["people"]) for r in self.rows("years")],
                         [(2001, 3012100), (2018, 3821590), (2019, 4239750), (2023, 4546240), (2024, 4693920)])

    def test_newest_release_is_followed(self):
        newer = [dict(SEARCH[1], title="Tax - Income distribution for individuals 2025", url="/table/NEW")]
        self.assertTrue(self.ask("years", results=[*SEARCH, *newer])[1]["meta"]["source_url"].endswith("/table/NEW"))

    def test_bad_questions(self):
        for argv in (("bands", "--year", "1999"), ("bands", "--year", "2018", "--grouped"), ("bands", "--income", "-5"), ("bands", "--income", "lots"),
                     ("bands", "--income", "5", "--from", "1"), ("bands", "--from", "9", "--to", "1"), ("ages", "--year", "2010"),
                     ("percentiles", "--year", "2018"), ("bands", "--income="), ()):
            code, payload = self.ask(*argv)
            self.assertEqual((code, payload["results"]), (2, []), argv)
        self.assertIn("2001 to 2024", self.ask("bands", "--year", "1999")[1]["error"]["message"])

    def test_one_odd_row_is_named_not_fatal(self):
        book = altered(b"<v>1567.71</v>", b"<v>n/a</v>")
        code, payload = self.ask("bands", book=book)
        self.assertEqual((code, payload["meta"]["partial"], payload["meta"]["skipped_count"]), (0, True, 1))
        self.assertEqual(payload["meta"]["skipped"][0]["band"], "$99,001 - $100,000")
        self.assertIn("PARTIAL ANSWER", self.ask("bands", book=book, json_flag=False)[1])

    def test_changed_source(self):
        for kw in ({"book": b"<html>Not found</html>"}, {"book": BOOK[:4000]}, {"results": []}, {"results": SEARCH[:1]},
                   {"book": altered(b"Number of People", b"Something Else", "xl/sharedStrings.xml")},
                   {"book": altered(b">Total<", b">Sum<", "xl/sharedStrings.xml")}):
            code, payload = self.ask("bands", **kw)
            self.assertEqual((code, payload["results"]), (6, []), kw.keys())

    def test_blocked_and_down(self):
        code, payload = self.ask("years", error=nzfetch.RateLimited("429", retry_after="60"))
        self.assertEqual((code, payload["error"]["retry_after"]), (4, "60"))
        self.assertEqual(self.ask("years", error=nzfetch.FetchError("down"))[0], 5)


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
