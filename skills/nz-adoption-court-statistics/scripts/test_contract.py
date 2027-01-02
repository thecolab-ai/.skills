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
BOOK = (FIXTURES / "children-adopted.xlsx").read_bytes()


def page(results) -> bytes:
    return ("<script>app.render_search_results(x, {\n results: " + json.dumps(results) + ",\n more: 1});</script>").encode()


def altered(find: bytes, replace: bytes, part: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(BOOK)) as old, zipfile.ZipFile(out, "w") as new:
        for name in old.namelist():
            body = old.read(name)
            if name == part:
                assert find in body, find
                body = body.replace(find, replace, 1)
            new.writestr(name, body)
    return out.getvalue()


class Adoptions(unittest.TestCase):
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

    def test_national(self):
        rows = self.rows("national")
        self.assertEqual(rows[-1], {"june_year": 2025, "filed": 130, "granted": 136, "not_granted": 28, "decided": 164})
        self.assertEqual((len(rows), rows[0]["june_year"]), (10, 2016))
        self.assertEqual(len(self.rows("national", "--year", "2020")), 1)

    def test_court(self):
        row, = self.rows("court", "wellington", "--year", "2025")
        self.assertEqual((row["filed"], row["granted"], row["area"]), (16, 10, "Wellington"))
        self.assertEqual(self.rows("court", "Whangarei", "--year", "2025")[0]["court"], "Whangārei")
        self.assertEqual(len(self.rows("court", "Wellington")), 10)

    def test_published_zero_stays_zero_and_dash_is_unknown(self):
        self.assertEqual(self.rows("court", "Gore", "--year", "2025")[0]["filed"], 0)
        self.assertIsNone(cli.adoptions.count("-"))
        self.assertIsNone(cli.adoptions.count(None))

    def test_courts_and_areas(self):
        rows = self.rows("courts", "--area", "waitemata")
        self.assertEqual([(r["court"], r["filed"]) for r in rows], [("North Shore", 4), ("Waitākere", 6), ("Justice service area total", 10)])
        self.assertEqual({r["june_year"] for r in self.rows("courts")}, {2025})

    def test_children(self):
        rows = self.rows("children")
        self.assertEqual([(r["by"], r["category"], r["children"]) for r in rows][:2], [("gender", "Female", 67), ("gender", "Male", 68)])
        self.assertEqual(sum(r["children"] for r in rows if r["by"] == "age group"), 136)

    def test_provenance_and_warning(self):
        meta = self.ask("national")[1]["meta"]
        self.assertEqual((meta["latest_data"], meta["licence"]), ("2025-06-30", "CC BY 4.0"))
        self.assertIn("Do not divide", meta["note"])

    def test_newest_release_is_followed(self):
        newer = {**next(r for r in SEARCH if "filed" in r["title"]), "title": "Justice - Adoption applications filed, by court 2016–2026", "url": "/table/NEW"}
        self.assertTrue(self.ask("national", results=[*SEARCH, newer])[1]["meta"]["source_url"].endswith("/table/NEW"))

    def test_bad_questions(self):
        for argv in (("court", "Narnia"), ("court", "!"), ("court", " "), ("court",), ("national", "--year", "2015"), ("courts", "--year", "0"),
                     ("national", "--year", "0"), ("courts", "--area", "Mordor"), ()):
            code, payload = self.ask(*argv)
            self.assertEqual((code, payload["results"]), (2, []), argv)
        self.assertIn("Wellington", self.ask("court", "Narnia")[1]["error"]["message"])

    def test_one_odd_figure_is_named(self):
        book = altered(b'<c r="L18"><v>40</v>', b'<c r="L18"><v>4x</v>', "xl/worksheets/sheet2.xml")
        code, payload = self.ask("court", "Auckland", book=book)
        self.assertEqual((code, payload["meta"]["skipped_count"], payload["results"][-1]["filed"], payload["results"][-1]["granted"]), (0, 1, None, 36))
        self.assertNotIn("partial", self.ask("court", "Wellington", book=book)[1]["meta"])

    def test_changed_source(self):
        for kw in ({"book": b"<html>503</html>"}, {"results": []}, {"results": SEARCH[1:2]},
                   {"book": altered(b">Total applications<", b">All<", "xl/sharedStrings.xml")},
                   {"book": altered(b">Justice service area total<", b">Sum<", "xl/sharedStrings.xml")},
                   {"book": altered(b">2024/2025<", b">2024/2026<", "xl/sharedStrings.xml")}):
            code, payload = self.ask("national", **kw)
            self.assertEqual((code, payload["results"]), (6, []), kw.keys())

    def test_blocked_and_down(self):
        self.assertEqual(self.ask("national", error=nzfetch.Blocked("403"))[0], 4)
        self.assertEqual(self.ask("national", error=nzfetch.FetchError("HTTP 503"))[0], 5)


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
