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


SEARCH = json.loads((FIXTURES / "search-results.json").read_text(encoding="utf-8"))
CHARTS = json.loads((FIXTURES / "charts.json").read_text(encoding="utf-8"))
PRISON = (FIXTURES / "prison.csv").read_bytes()
TABLES = {"community": "ZbzBiaY38uOKeAMI", "post-prison": "J69cspHClVrokedo"}


def page(results) -> bytes:
    return ("<script>app.render_search_results(x, {\n results: " + json.dumps(results) + ",\n more: 1});</script>").encode()


class SentenceStarts(unittest.TestCase):
    def ask(self, *argv, results=SEARCH, csv=PRISON, charts=CHARTS, change=("", ""), error=None, json_flag=True):
        def fetch(url):
            if error:
                raise error
            if "/search/" in url:
                return page(results)
            for series, code in TABLES.items():
                if url.endswith("/table/" + code):
                    return page(charts[series])
            if "/chart/" in url:
                return (FIXTURES / f"chart-{url.rsplit('/', 1)[1]}.html").read_bytes().replace(*(c.encode() for c in change))
            self.assertIn("a92lzpRKmyZ4b4lR", url)
            return csv
        return run_cli(fetch, *argv, json_flag=json_flag)

    def rows(self, *argv, **kw):
        code, payload = self.ask(*argv, **kw)
        self.assertEqual(code, 0, payload)
        self.assertNotIn("status", payload)
        return payload["results"]

    def test_totals_by_year(self):
        rows = self.rows("prison")
        self.assertEqual([r["june_year"] for r in rows], [2023, 2024])
        self.assertEqual(rows[1], {"june_year": 2024, "offence": "All", "age": "All", "sex": "All", "ethnicity": "All", "length": "All", "starts": 6885})

    def test_one_split_uses_latest_year_and_ends_with_total(self):
        rows = self.rows("prison", "--by", "length")
        self.assertEqual(({r["june_year"] for r in rows}, rows[-1]["length"], rows[-1]["starts"]), ({2024}, "All", 6885))
        self.assertEqual({r["length"]: r["starts"] for r in rows}["6 months or less"], 1590)

    def test_filters(self):
        self.assertEqual(self.rows("prison", "--ethnicity", "maori", "--year", "2024")[0]["starts"], 4041)
        self.assertEqual(self.rows("prison", "--sex", "female", "--year", "2024")[0]["starts"], 567)
        self.assertEqual(self.rows("prison", "--sex", "male", "--year", "2024")[0]["sex"], "Male")
        row, = self.rows("prison", "--offence", "burglary", "--sex", "female", "--year", "2024")
        self.assertIn("burglary", row["offence"])
        self.assertEqual(self.rows("prison", "--age", "60 and over", "--year", "2024")[0]["age"], "60 and over")

    def test_combination_with_no_row_is_empty_and_never_zero(self):
        code, payload = self.ask("prison", "--offence", "homicide", "--length", "6 months or less", "--year", "2024")
        self.assertEqual((code, payload["results"]), (0, []))
        self.assertIn("no row for 1 of the 1", payload["meta"]["not_listed"])

    def test_community_and_post_prison(self):
        self.assertEqual({r["type"]: r["starts"] for r in self.rows("community")}["Home detention"], 3384)
        by_age = self.rows("community", "--by", "age")
        self.assertEqual(by_age[-1], {"june_year": 2024, "type": "All", "age": "60 and over", "sex": "Male", "starts": 963})
        by_sex = self.rows("post-prison", "--by", "sex")
        self.assertEqual((by_sex[-1]["june_year"], by_sex[-1]["starts"], len(by_sex)), (2024, 7368, 44))

    def test_provenance_and_age_of_data(self):
        meta = self.ask("community")[1]["meta"]
        self.assertEqual((meta["latest_data"], meta["licence"]), ("2024-06-30", "CC BY 4.0"))
        self.assertIn("stops at June 2024", meta["newer_figures"])
        self.assertIn("not people", meta["note"])

    def test_newest_release_is_followed(self):
        old = next(r for r in SEARCH if "sentenced prisoner" in r["title"])
        newer = {**old, "title": old["title"].replace("2024", "2025"), "url": "/table/NEW"}
        self.assertTrue(self.ask("prison", results=[*SEARCH, newer])[1]["meta"]["source_url"].endswith("/table/NEW"))

    def test_bad_questions(self):
        for argv in (("prison", "--offence", "jaywalking"), ("prison", "--year", "1990"), ("prison", "--year", "0"), ("prison", "--by", "sex", "--sex", "male"),
                     ("prison", "--offence", "offences"), ("prison", "--sex", " "), ("community", "--type", "detention"), ("community", "--type", "home", "--by", "sex"),
                     ("post-prison", "--type", "fine"), ("post-prison", "--by", "age"), ()):
            code, payload = self.ask(*argv)
            self.assertEqual((code, payload["results"]), (2, []), argv)

    def test_one_odd_row_is_named(self):
        odd = PRISON.replace(b",1590,", b",..,")
        self.assertNotEqual(odd, PRISON)
        code, payload = self.ask("prison", "--by", "length", csv=odd)
        self.assertEqual((code, payload["meta"]["partial"], payload["meta"]["skipped_count"]), (0, True, 1))
        self.assertNotIn("partial", self.ask("prison", "--by", "sex", csv=odd)[1]["meta"])
        payload = self.ask("community", change=("3,384", "S"))[1]
        self.assertEqual((payload["meta"]["skipped_count"], len(payload["results"])), (1, 4))

    def test_changed_source(self):
        for argv, kw in ((("prison",), {"csv": b"<html>busy</html>"}), (("prison",), {"results": []}), (("prison",), {"csv": PRISON[:600]}),
                         (("community",), {"charts": {"community": []}}), (("community",), {"change": ("offender population", "muster")}),
                         (("community",), {"change": ("Number of", "Share of")})):
            code, payload = self.ask(*argv, **kw)
            self.assertEqual((code, payload["results"]), (6, []), kw.keys())

    def test_blocked_and_down(self):
        self.assertEqual(self.ask("prison", error=nzfetch.Blocked("403"))[0], 4)
        busy = nzfetch.FetchError("HTTP 503")
        busy.status = 503
        self.assertEqual(self.ask("prison", error=busy)[0], 5)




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
