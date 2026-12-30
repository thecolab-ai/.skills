#!/usr/bin/env python3
"""Check Temuka livestock sale listings without network access."""
from datetime import datetime
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = "".join(json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8")))


class Checks(unittest.TestCase):
    def ask(self, *args, page=PAGE, code=0, year=2026):
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli, "fetch", side_effect=[page]):
            clock.now.return_value = datetime(year, 12, 24)
            data = cli.read([*args, "--json"])
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(data.get("error", {}).get("code", 0), code)
        if code:
            self.assertEqual(data["results"], [])
        return data

    def test_schedule(self):
        data = self.ask("--title", "WEEKLY", "--date", "2027-01-05")
        self.assertEqual((data["meta"]["total"], data["meta"]["returned"]), (3, 1))
        self.assertTrue(data["meta"]["paging_complete"])
        self.assertEqual(data["results"][0]["schedule_note"],
                         "Cattle from 10:30 a.m. Sheep from 12:00 noon")
        calf = self.ask("--title", "heifer")["results"][0]
        self.assertEqual(calf["schedule_note"], "Start time to be confirmed")
        self.assertNotIn("00:00", str(calf))
        mixed = cli.parse(PAGE, datetime(2027, 1, 7).date())
        self.assertEqual([r["past_date"] for r in mixed], [True, False, False])
        expired = self.ask(year=2027)
        self.assertIn("only past dates", expired["meta"]["scope"])
        self.assertTrue(all(r["past_date"] for r in expired["results"]))

    def test_notes_and_links(self):
        rows = self.ask("--search", "“Shēep—from”", "--date", "2027-01-05")["results"]
        self.assertEqual([row["sale_id"] for row in rows], ["7567"])
        self.assertEqual(rows[0]["detail_url"], cli.URL + "/weekly-sales/weekly-sale-2027-01-05")
        self.ask("--title", "sheep", code=2)
        self.ask("--search", "’", code=2)
        self.ask("--search", "sheep", "--title", "store", code=2)
        other = PAGE.replace("/sales/weekly-sales/", "//example.invalid/")
        self.assertIsNone(self.ask(page=other)["results"][0]["detail_url"])
        alternate = PAGE.replace("/sales/weekly-sales/", "/tessco/sales/")
        self.assertIn("/tessco/sales/", self.ask(page=alternate)["results"][0]["detail_url"])

    def test_partial(self):
        for old, new, skipped in [('Jan 5', 'Jan 6', '7567'), ('event-title', 'heading', '7567'),
                                  ('Weekly Sale', ' ', '7567'), ('article-body', 'copy', '7567'),
                                  ('Start time to be confirmed', '', '7759'),
                                  ('10:30 a.m.', '<del>10:30 a.m.</del>', '7567'),
                                  ('Weekly Sale', 'Weekly S�le', '7567')]:
            with self.subTest(old=old):
                page = PAGE.replace(old, new, 1)
                data = self.ask(page=page)
                meta = data["meta"]
                self.assertEqual((meta["skipped_count"], meta["returned"], meta["total"]), (1, 2, 3))
                self.assertIn(skipped, meta["skipped"][0])
                self.assertIn(skipped, meta["scope"])
                self.assertNotIn(skipped, [row["sale_id"] for row in data["results"]])
                self.ask("--title", "absent", page=page, code=6)

    def test_changes(self):
        for old, new in [('aid-7567', 'aid-7587'), ('</article>', ''), ('<article', '<aside'),
                         ('</html>', '<a rel="next"></a></html>'), ('</html>', '')]:
            with self.subTest(old=old):
                self.ask(page=PAGE.replace(old, new, 1), code=6)
        self.ask(page=PAGE.replace("article-body", "copy"), code=6)
        self.ask(page=PAGE.replace("</html>", "Bad gateway</html>"), code=6)
        self.ask(page="", code=6)

    def test_unaccounted_dates(self):
        extra = '<time datetime="2027-01-08T12:00:00">Jan 8, 2027</time>'
        self.ask(page=PAGE.replace("</html>", extra + "</html>"), code=6)
        changed = PAGE.replace("</h3>", "</h3>" + extra, 1)
        self.assertIn("7567", self.ask(page=changed)["meta"]["skipped"][0])
        self.ask("--title", "weekly", page=changed, code=6)

    def test_errors(self):
        for arg in ("zzz", " "):
            self.ask("--title", arg, code=2)
        for arg in ("2027-02-29", "2027-01-09", "2027-1-5", ""):
            self.ask("--date", arg, code=2)
        self.ask(page=cli.nzfetch.Blocked("wall"), code=4)
        self.ask(page=cli.nzfetch.FetchError("down"), code=5)
        err = self.ask(page=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
        self.assertEqual(err["error"]["retry_after"], "30")


def passed():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output).run(suite)
    if not result.wasSuccessful():
        print(output.getvalue())
    return result.wasSuccessful() and result.testsRun > 0


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")


def check_empty():
    import re
    empty = re.sub(r"<article.*?</article>", "", PAGE, flags=re.S)
    from contextlib import redirect_stdout
    with patch.object(cli, "fetch", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.read([])["results"] == []
        assert cli.main([]) == 0 and "No sales listed" in out.getvalue()
    for bad in (empty.replace("</html>", "<a rel='next'></a></html>"), PAGE.replace("article", "aside"), empty.replace("</div>", "Unavailable</div>")):
        with patch.object(cli, "fetch", return_value=bad):
            assert cli.read([])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", cli.URL + "/other")):
        assert cli.read([])["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("sale tests failed")
    report["checks"].append("sale fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
