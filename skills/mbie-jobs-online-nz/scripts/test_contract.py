#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import io
import json
import os
import stat
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

sys.path.insert(0, str(SKILL_DIR / "scripts"))

import cli  # noqa: E402
import jobs_online  # noqa: E402
from contract_test import audit_skill  # noqa: E402

ENTRY_SCRIPTS = (
    "scripts/cli.py",
    "scripts/smoke_test.py",
    "scripts/test_contract.py",
)


def check_entry_script_modes(skill_dir: Path) -> list[str]:
    """Ensure skill entry scripts carry executable permissions (mode 0755)."""
    errors: list[str] = []
    for rel_path in ENTRY_SCRIPTS:
        path = skill_dir / rel_path
        if not path.is_file():
            errors.append(f"missing entry script: {rel_path}")
            continue
        mode = stat.S_IMODE(path.stat().st_mode)
        if not (os.access(path, os.X_OK) and (mode & stat.S_IXUSR)):
            errors.append(f"{rel_path} must be executable (0755), found {mode:04o}")
    return errors


NAME = "jobs-online-all-unadjusted-quarterly-data-consolidated-{}.csv"
QUARTERS = {"march-2026": "1/03/2026", "june-2026": "1/06/2026", "september-2026": "1/09/2026"}


class NewestFile(unittest.TestCase):
    """Offline: which quarterly file is chosen, and what happens when it cannot be."""

    def run_cli(self, *argv, files=tuple(QUARTERS), index=None, errors=None, today="2026-12-22", dates=None):
        self.requested = []

        def fetch_bytes(url, **_):
            self.requested.append(url.rsplit("/", 1)[-1])
            if url.endswith("/jobs-online"):
                if index is None:
                    raise cli.nzfetch.Blocked("bot-challenge interstitial")
                return index.encode(), "text/html", url
            for quarter, error in (errors or {}).items():
                if url.endswith(NAME.format(quarter)):
                    raise error
            for quarter in files:
                if url.endswith(NAME.format(quarter)):
                    day = (dates or QUARTERS).get(quarter, "1/12/2026")
                    old = "1/12/2010,Auckland,Construction,100\n"
                    text = "ACTUAL_DATE,KEYA,KEYBB,AVI_SUM\n" + old + f"{day},Auckland,Construction,112.5\n"
                    return text.encode(), "text/csv", url
            raise cli.nzfetch.FetchError(f"HTTP 404 from {url}")

        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_bytes", fetch_bytes), \
                mock.patch.object(cli, "utc_now", lambda: f"{today}T00:00:00Z"), \
                mock.patch.object(sys, "argv", ["cli.py", *argv, "--json"]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main()
        return code, json.loads(out.getvalue() or err.getvalue())

    def test_latest_uses_the_newest_published_file(self):
        code, payload = self.run_cli("latest")
        self.assertEqual((code, payload["data"][0]["period"]), (0, "2026-09-01"))
        self.assertEqual(payload["meta"]["data_quarter"], "2026-09")
        self.assertIn("2026-09", payload["source"]["freshness"])

    def test_index_page_links_win(self):
        page = "".join(f'<a href="/assets/x/{NAME.format(q)}">CSV</a>' for q in ("september-2026", "march-2026"))
        code, payload = self.run_cli("latest", index=page)
        self.assertEqual((code, payload["meta"]["file_found_by"]), (0, "index page"))
        self.assertEqual(self.requested, ["jobs-online", NAME.format("september-2026")])

    def test_next_release_is_found_without_a_code_change(self):
        code, payload = self.run_cli("latest", files=[*QUARTERS, "december-2026"], today="2027-02-10")
        self.assertEqual((code, payload["meta"]["data_quarter"]), (0, "2026-12"))

    def test_blocked_or_failed_file_never_falls_back_to_an_older_one(self):
        for error, expected in ((cli.nzfetch.Blocked("HTTP 403"), 4), (cli.nzfetch.FetchError("HTTP 503 from x"), 5)):
            code, payload = self.run_cli("latest", errors={"september-2026": error})
            self.assertEqual(code, expected)
            self.assertNotIn("data", payload)

    def test_stale_file_is_flagged(self):
        _, payload = self.run_cli("latest", today="2027-08-01")
        self.assertTrue(any(w.startswith("STALE") for w in payload["warnings"]))

    def test_quarters_count_from_the_last_one_that_ended(self):
        for today, behind, first_try in (("2026-09-30", -1, "june-2026"), ("2026-10-01", 0, "september-2026"), ("2026-12-01", 0, "september-2026"),
                                         ("2026-12-31", 0, "september-2026"), ("2027-01-01", 1, "december-2026"), ("2027-03-31", 1, "december-2026"),
                                         ("2027-04-01", 2, "march-2027")):
            self.assertEqual(jobs_online.quarters_behind("2026-09", date.fromisoformat(today)), behind, today)
            self.run_cli("latest", today=today)
            self.assertEqual(self.requested[1], NAME.format(first_try), today)

    def test_unreadable_rows_are_reported_not_hidden(self):
        good = "ACTUAL_DATE,KEYA,KEYBB,AVI_SUM\n1/09/2026,Auckland,IT,112.5\n1/09/2026,Auckland,Hospitality,90\n"
        rows = jobs_online.parse_jobs_csv(good + ",,,\n", "x", "y")
        self.assertEqual([r["series"] for r in cli.select(rows, "series", "it", "industry")], ["IT"])
        for bad in ("1/06/2026,Auckland,IT,S\n", "2026-06-01,Auckland,IT,100\n", '1/06/2026,Auckland,IT,"1,101.5"\n', "1/06/2026,,IT,100\n"):
            unread = []
            self.assertEqual(len(jobs_online.parse_jobs_csv(good + bad, "x", "y", unread)), 2, bad)
            self.assertEqual(unread, [4], bad)
            with mock.patch.object(cli, "discover_latest_csv", return_value=((good + bad).encode(), "x", "2026-09", "index page")), \
                    mock.patch.object(sys, "argv", ["cli.py", "region", "Auckland", "--json"]), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(cli.main(), 0)
            payload = json.loads(out.getvalue())
            self.assertFalse(payload["meta"]["complete"])
            self.assertTrue(any(w.startswith("INCOMPLETE: 1 row") for w in payload["warnings"]), payload["warnings"])

    def test_no_file_or_mislabelled_file_is_an_error(self):
        self.assertEqual(self.run_cli("latest", files=[])[0], 6)
        self.assertEqual(self.run_cli("latest", dates={"september-2026": "1/06/2026"})[0], 6)

    def test_lookups_are_newest_first_and_report_totals(self):
        _, payload = self.run_cli("industry", "construction", "--limit", "1")
        self.assertEqual(payload["data"][0]["period"], "2026-09-01")
        self.assertEqual((payload["meta"]["matched"], payload["meta"]["complete"]), (2, False))

    def test_unknown_filters_are_errors(self):
        for argv in (("region", "Narnia"), ("industry", "piracy"), ("trend", "--from", "2027-01-01", "--to", "2027-02-01")):
            self.assertEqual(self.run_cli(*argv)[0], 2)


def main() -> int:
    result = audit_skill(SKILL_DIR)
    mode_errors = check_entry_script_modes(SKILL_DIR)
    result["errors"].extend(mode_errors)
    result["checks"].append("entry_script_modes")
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(NewestFile))
    result["checks"].append("newest_file")
    result["errors"].extend(f"{case.id()}: {trace.strip().splitlines()[-1]}" for case, trace in outcome.failures + outcome.errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
