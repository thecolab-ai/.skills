#!/usr/bin/env python3
"""Deterministic contract test: repository checks plus offline checks on data cut from the source files."""
import contextlib
import copy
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

FILES = {path.name: json.loads(path.read_text(encoding="utf-8")) for path in (SKILL / "tests/fixtures").glob("*.json")}


class Case(unittest.TestCase):
    def run_cli(self, *argv, change=None, fail=None, as_json=True):
        """Run the command on the fixtures. `change` edits a copy of the data first; `fail` is raised instead of an answer."""
        def fetch(url, **_):
            if fail:
                raise fail
            payload = copy.deepcopy(FILES[url.rsplit("/", 1)[-1]])
            return (change(payload) or payload) if change else payload

        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_json", fetch), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main([*argv, *(["--json"] if as_json else [])])
        if not as_json:
            return code, out.getvalue() + err.getvalue()
        payload = json.loads(out.getvalue())
        self.assertNotIn("status", payload)
        self.assertTrue(payload["meta"]["source_url"].startswith("https://") and payload["meta"]["retrieved_at"].endswith("Z"))
        if code:
            self.assertEqual((payload["results"], payload["error"]["code"]), ([], code))
        return code, payload

    def rows(self, *argv, **kw):
        code, payload = self.run_cli(*argv, **kw)
        self.assertEqual(code, 0, payload)
        return payload["results"], payload["meta"]

    def refused(self, *argv, has="", **kw):
        code, payload = self.run_cli(*argv, **kw)
        self.assertEqual(code, 2, (argv, payload))
        self.assertIn(has, payload["error"]["message"])

    def test_blocked_down_limited_or_moved(self):
        gone = cli.nzfetch.FetchError("HTTP 404")
        gone.status = 404
        for error, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5), (gone, 6),
                            (cli.nzfetch.UnexpectedReply("not JSON"), 6), (cli.nzfetch.WrongPage("redirected"), 6)):
            self.assertEqual(self.run_cli(*SAMPLE, fail=error)[0], code)
        payload = self.run_cli(*SAMPLE, fail=cli.nzfetch.RateLimited("slow down", retry_after="60"))[1]
        self.assertEqual((payload["error"]["code"], payload["error"]["retry_after"]), (4, "60"))

    def test_changed_file_is_an_error(self):
        for change in (lambda p: {"error": "x"}, lambda p: [p[0], {"data": {}}], lambda p: [p[0]], lambda p: [p[0], {"data": []}]):
            code, payload = self.run_cli(*SAMPLE, change=change)
            self.assertEqual(code, 6, payload)

    def test_text_answer_names_source_and_dates(self):
        code, text = self.run_cli(*SAMPLE, as_json=False)
        self.assertEqual(code, 0, text)
        for part in (cli.PAGE, "retrieved 20", "data to 20"):
            self.assertIn(part, text)


SAMPLE = ("benefits", "Otago")


class Fixtures(Case):
    def test_regression(self):
        def damaged(p):
            data = p[1]["data"]
            data["2026-03-31"] = None
            data["2099-03-31"] = data["2026-09-30"]
            row = next(r for r in data["2026-09-30"]["Total"] if r["Category"] == "Otago")
            row["Agree"] = 110

        rows, meta = self.rows(*SAMPLE, "--all-waves", change=damaged)
        self.assertEqual(len(rows), 3)
        self.assertEqual(meta["latest_data"], "2026-09-30")
        self.assertIsNone(rows[0]["percent"]["Agree"])
        self.assertTrue(meta["partial"])

        def gap(p):
            data = p[1]["data"]["2026-09-30"]["Otago"]
            key = "tourism_engagement_awareness_channels"
            data[key] = [r for r in data[key] if r["Category"] != "Don't know"]

        self.assertTrue(self.rows("engagement", "Otago", change=gap)[1]["partial"])
        _, meta = self.rows(*SAMPLE, change=lambda p: p[0].update(license=""))
        self.assertNotIn("licence", meta)
        code, text = self.run_cli(*SAMPLE, change=lambda p: p[0].update(license="Changed"), as_json=False)
        self.assertIn("Changed", text)

    def test_benefits_to_own_region(self):
        rows, meta = self.rows(*SAMPLE)
        self.assertEqual([r["visitors"] for r in rows], ["overall", "domestic", "international"])
        self.assertEqual((rows[0]["percent"]["Agree"], rows[0]["percent"]["Strongly agree"], rows[0]["wave_name"]), (45.8, 45.1, "Winter 2026"))
        self.assertIn("overall tourism benefits your region", rows[0]["question"])
        self.assertIn("Attribution 4.0", meta["licence"])
        self.assertNotIn("partial", meta)

    def test_benefits_to_new_zealand(self):
        (row,), _ = self.rows("benefits", "otago region", "--to", "new-zealand", "--visitors", "all")
        self.assertEqual((row["percent"]["Agree"], row["percent"]["Strongly agree"]), (32.5, 61.6))
        self.assertEqual(self.rows("benefits", "--to", "new-zealand")[0][0]["residents_of"], "All New Zealand")

    def test_impacts(self):
        (row,), _ = self.rows("impacts", "Otago", "--topic", "community", "--visitors", "international")
        self.assertEqual((row["percent"]["Positive"], row["percent"]["Very positive"]), (46.3, 19.1))
        self.assertEqual(len(self.rows("impacts", "Otago", "--all-waves")[0]), 16)

    def test_engagement(self):
        rows, meta = self.rows("engagement", "Otago")
        self.assertEqual((len(rows), rows[1]["percent"]["Yes"]), (4, 22.637))
        rows, meta = self.rows("engagement", "Gisborne")
        self.assertEqual(list(rows[0]["percent"]), ["Yes", "No"])
        self.assertNotIn("partial", meta)

    def test_names_and_comparison(self):
        self.assertEqual(self.rows("engagement", "Hawke's Bay")[0][0]["residents_of"], "Hawkes Bay")
        self.assertEqual(self.rows("engagement", "manawatu")[0][0]["residents_of"], "Manawatū-Whanganui")
        self.assertEqual(len({r["residents_of"] for r in self.rows("benefits", "all")[0]}), 17)

    def test_waves(self):
        self.assertEqual({r["wave"] for r in self.rows("benefits", "Otago", "--wave", "2026-03")[0]}, {"2026-03-31"})
        self.refused("benefits", "Otago", "--wave", "2025-03", has="published: 2026-03, 2026-09")
        self.refused("benefits", "Otago", "--wave", "2026-03", "--all-waves", has="not both")

    def test_bad_input(self):
        self.refused("benefits", "Queenstown", has="no region matches")
        for argv in (("impacts", "Otago", "--topic", "money"), ("impacts", "Otago", "--visitors", "all"), ("benefits", ""), ("benefits", "--wave", "2026")):
            self.refused(*argv)

    def test_one_odd_record_does_not_lose_the_rest(self):
        def odd(payload):
            wave = payload[1]["data"]["2026-09-30"]
            wave["Domestic"] = "?"
            wave["Total"].append(None)
            next(r for r in wave["International"] if r["Category"] == "Otago")["Agree"] = "many"

        rows, meta = self.rows(*SAMPLE, change=odd)
        self.assertEqual([r["visitors"] for r in rows], ["overall", "international"])
        self.assertIsNone(rows[1]["percent"]["Agree"])
        self.assertEqual(rows[0]["percent"]["Agree"], 45.8)
        self.assertEqual(len(meta["not_available"]), 4)

    def test_old_file_is_flagged(self):
        def old(payload):
            payload[1]["data"] = {k.replace("2026", "2021"): v for k, v in payload[1]["data"].items()}

        self.assertTrue(self.rows(*SAMPLE, change=old)[1]["warnings"][0].startswith("STALE"))


def main() -> int:
    result = audit_skill(SKILL)
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Fixtures))
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + outcome.testsRun
    result["checks"].append("source_fixtures")
    result["errors"].extend(f"{case.id()}: {trace.strip().splitlines()[-1]}" for case, trace in outcome.failures + outcome.errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
