#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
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

FILE = (SKILL / "tests/fixtures/monthly-statistics.csv").read_text(encoding="utf-8")


class Statistics(unittest.TestCase):
    def run_cli(self, *argv, answer=FILE, flags=("--json",)):
        fetch = mock.Mock(side_effect=answer if isinstance(answer, Exception) else None, return_value=answer)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_text", fetch), mock.patch.object(sys, "argv", ["cli.py", "stats", *argv, *flags]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                cli.main()
                code = 0
            except SystemExit as exc:
                code = exc.code
        text = out.getvalue()
        return code, json.loads(text) if text and flags == ("--json",) else text

    def test_default_is_the_newest_thirteen_months(self):
        code, data = self.run_cli()
        self.assertEqual((code, len(data["results"]), data["meta"]["latest_data"]), (0, 13, "2026-11"))
        self.assertEqual((data["results"][0]["month"], data["results"][-1]["liquidations"]), ("2025-11", 202))

    def test_part_year_is_labelled_and_compared_like_for_like(self):
        full, part = self.run_cli("--yearly", "--from", "2025-01")[1]["results"]
        self.assertEqual((full["liquidations"], full["complete_year"], full["same_period"]["liquidations"]), (2910, True, 2621))
        self.assertEqual((part["liquidations"], part["complete_year"], part["months"]), (2696, False, "January to November"))

    def test_same_period_follows_the_months_asked_for(self):
        full, part = self.run_cli("--yearly", "--from", "2025-01", "--to", "2026-06")[1]["results"]
        self.assertEqual((full["same_period"]["months"], part["months"]), ("January to June", "January to June"))

    def test_range_past_the_data_is_flagged_or_refused(self):
        self.assertIn("newest month published is 2026-11", self.run_cli("--from", "2026-10", "--to", "2030-01")[1]["warnings"][0])
        for argv in (("--from", "2030-01"), ("--from", "2025-13"), ("--from", "2026-05", "--to", "2026-01"), ("--to", "2001-01")):
            self.assertEqual(self.run_cli(*argv)[0], 2, argv)

    def test_changed_file_fails(self):
        lines = FILE.splitlines()
        for text in (FILE.replace("Company_liquidations", "Liquidations"), "\n".join(lines[:3] + lines[4:]), lines[0],
                     FILE.replace('"January"', '"February"', 1), "<html>Not found</html>", FILE.replace("2026,11,", "2026,11x,")):
            self.assertEqual(self.run_cli(answer=text), (6, ""))

    def test_blocked_and_down(self):
        self.assertEqual(self.run_cli(answer=cli.nzfetch.Blocked("403"))[0], 4)
        self.assertEqual(self.run_cli(answer=cli.nzfetch.FetchError("HTTP 500"))[0], 5)

    def test_plain_and_markdown_tables(self):
        text = self.run_cli("--yearly", "--from", "2025-01", flags=())[1]
        self.assertIn("2025 (January to November)", text)
        self.assertIn(cli.STATS_URL, text)
        self.assertIn("| 2026-11 | 4,462 |", self.run_cli(flags=("--output", "md"))[1])


def main() -> int:
    result = audit_skill(SKILL)
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Statistics))
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + outcome.testsRun
    result["checks"].append("statistics_fixtures")
    result["errors"].extend(f"{case.id()}: {trace.strip().splitlines()[-1]}" for case, trace in outcome.failures + outcome.errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
