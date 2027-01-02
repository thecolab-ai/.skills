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


PAGE = (FIXTURES / "page.html").read_bytes()
HEAD = (FIXTURES / "headcount.csv").read_bytes()
FTE = (FIXTURES / "fte.csv").read_bytes()


class RegionalWorkforce(unittest.TestCase):
    def ask(self, *argv, page=PAGE, head=HEAD, fte=FTE, error=None, json_flag=True):
        def fetch(url):
            if error:
                raise error
            return head if "headcount" in url else fte if url.endswith(".csv") else page
        return run_cli(fetch, *argv, json_flag=json_flag)

    def rows(self, *argv, **kw):
        code, payload = self.ask(*argv, **kw)
        self.assertEqual(code, 0, payload)
        self.assertNotIn("status", payload)
        return payload["results"]

    def test_region(self):
        rows = self.rows("region", "wellington")
        self.assertEqual([(r["sector"], r["employees"]) for r in rows][:3], [("Public Service", 26840), ("Health sector", 11400), ("Education sector", 18800)])
        self.assertEqual((len(rows), rows[-1]["sector"]), (7, "Private sector"))
        self.assertEqual({r["year"] for r in self.rows("region", "Otago", "--year", "2025")}, {2025})

    def test_region_names_people_use(self):
        for name, region in (("Hawke's Bay", "Hawkes Bay"), ("Manawatū-Whanganui", "Manawatu-Wanganui"), ("nz", "New Zealand"), ("bay of plenty", "Bay of Plenty")):
            self.assertEqual({r["region"] for r in self.rows("region", name)}, {region})

    def test_central_government_in_auckland_matches_the_page(self):
        rows = {r["sector"]: r["employees"] for r in self.rows("region", "Auckland")}
        self.assertEqual(sum(v for k, v in rows.items() if k not in {"Private sector", "Local government"}), 126300)

    def test_sector_ends_with_national_figure(self):
        rows = self.rows("sector", "councils")
        self.assertEqual((rows[-1]["region"], rows[-1]["employees"], rows[0]["region"]), ("New Zealand", 60000, "Auckland"))

    def test_history(self):
        self.assertEqual([(r["year"], r["employees"]) for r in self.rows("history", "--region", "Wellington")][-1], (2026, 26840))

    def test_pair_the_source_does_not_count_is_not_a_zero(self):
        for argv in (("history", "--region", "overseas", "--sector", "health"), ("region", "unknown", "--year", "2025")):
            code, payload = self.ask(*argv)
            self.assertEqual((code, payload["results"]), (0, []))
            self.assertIn("not zero", payload["meta"]["not_counted"])

    def test_fte(self):
        rows = self.rows("fte")
        self.assertEqual({r["at"] for r in rows}, {"2026-06-30"})
        self.assertEqual({r["region"]: r["fte"] for r in rows}["Wellington"], 26316.5)
        self.assertEqual([r["at"] for r in self.rows("fte", "--region", "Otago")], ["2000-06-30", "2025-06-30", "2026-06-30"])
        self.assertEqual(self.ask("fte")[1]["meta"]["latest_data"], "2026-06-30")

    def test_small_places_and_their_coverage(self):
        code, payload = self.ask("region", "overseas")
        self.assertEqual((code, len(payload["results"])), (0, 1))
        self.assertIn("Public Service only", payload["meta"]["coverage"])

    def test_bad_questions(self):
        for argv in (("region", "Narnia"), ("region", "!"), ("region",), ("region", "Otago", "--year", "1999"), ("region", "Otago", "--year", "0"), ("sector", "police"),
                     ("fte", "--region", "Otago", "--year", "2026"), ("fte", "--region", " "), ("history", "--sector", "s"), ()):
            code, payload = self.ask(*argv)
            self.assertEqual((code, payload["results"]), (2, []), argv)

    def test_one_odd_row_is_named(self):
        head = HEAD.replace(b"2026,Wellington,Health Sector,11400", b"2026,Wellington,Health Sector,S")
        self.assertNotEqual(head, HEAD)
        code, payload = self.ask("region", "Wellington", head=head)
        self.assertEqual((code, len(payload["results"]), payload["meta"]["skipped_count"]), (0, 6, 1))
        self.assertIn("Health", payload["meta"]["skipped"][0]["row"])

    def test_changed_source(self):
        for kw in ({"page": b"<html></html>"}, {"head": b"<html>oops</html>"}, {"head": HEAD[:900]}, {"head": HEAD.replace(b"Employees", b"People", 1)},
                   {"head": HEAD + HEAD.splitlines()[1] + b"\n"}, {"page": PAGE.replace(b"/assets", b"https://example.org/assets")}):
            code, payload = self.ask("region", "Wellington", **kw)
            self.assertEqual((code, payload["results"]), (6, []), kw.keys())
        self.assertEqual(self.ask("fte", fte=FTE[:200])[0], 6)

    def test_blocked_and_down(self):
        self.assertEqual(self.ask("fte", error=nzfetch.Blocked("403"))[0], 4)
        self.assertEqual(self.ask("fte", error=nzfetch.FetchError("HTTP 503"))[0], 5)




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
