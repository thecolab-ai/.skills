#!/usr/bin/env python3
"""Check Nelson trail groups and labels without network access."""
from datetime import datetime
import io
from contextlib import redirect_stdout
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))


def index(rows):
    return ('<title>Mountain Bike Trail Status</title><strong>Last updated: </strong>1 November 2026'
            '<p>less than 24hrs</p><table><tbody>' + "".join(rows) + '</tbody></table></html>')


PAGE = index(SAMPLE)


class Checks(unittest.TestCase):
    def ask(self, *args, page=PAGE, code=0, final=None):
        def fetch_page(url, **kwargs):
            if isinstance(page, Exception):
                raise page
            return page.encode(), "text/html", final or url

        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch_page):
            clock.now.return_value = datetime(2026, 12, 24)
            out = cli.read([*args, "--json"])
        self.assertTrue(out["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(out.get("error", {}).get("code", 0), code, out.get("error"))
        if code:
            self.assertEqual(out["results"], [])
        return out

    def test_sites(self):
        data = self.ask("--trail", "Kowhai")
        self.assertEqual(data["meta"]["latest_data"], "2026-11-01")
        self.assertTrue(data["meta"]["over_30_days_old"])
        self.assertEqual(data["meta"]["total"], 4)
        self.assertTrue(data["meta"]["paging_complete"])
        hill, park = data["results"]
        self.assertEqual(hill["trail"], "Test Kōwhai")
        self.assertIsNone(hill["further_information"])
        self.assertEqual(park["group"], "Example Park")
        self.assertEqual(park["label"], "Open")
        self.assertIn("closure", park["further_information"])
        self.assertEqual(self.ask("--group", "EXAMPLE PARK", "--trail", "Kōwhai")["results"], [park])
        self.assertEqual(self.ask("--label", "closed")["results"], self.ask("--trail", "101")["results"])
        self.assertIsNone(self.ask("--trail", "Other")["results"][0]["further_information"])

    def test_search(self):
        page = PAGE.replace("101", "P51").replace("Other", "Test&rsquo;s (Upper)")
        closed = self.ask("--label", "CLOSED", page=page)["results"]
        self.assertEqual(closed, self.ask("--trail", "P-51", page=page)["results"])
        self.assertEqual(closed[0]["trail"], "P51")
        upper = self.ask("--trail", "Tēst’s–upper", page=page)["results"]
        self.assertEqual(upper[0]["trail"], "Test’s (Upper)")
        road = self.ask("--note", "access–closure", "--label", "Open", page=page)["results"]
        self.assertEqual([r["group"] for r in road], ["Example Park"])
        self.ask("--note", "closure", "--label", "closed", code=2)
        dash = PAGE.replace("<td>-</td>", "<td>&mdash;</td>")
        self.assertIsNone(self.ask(page=dash)["results"][0]["further_information"])

    def test_duplicate_with_unknown_status(self):
        unknown = SAMPLE[3].replace("Closed", "Unknown")
        for pair in ([unknown, SAMPLE[3]], [SAMPLE[3], unknown]):
            with self.subTest(pair=pair):
                self.ask("--trail", "101", page=index(SAMPLE[:3] + pair), code=6)

    def test_next_page_path(self):
        self.ask(page=PAGE.replace("</html>", '<a href="/page/2/">Next</a></html>'), code=6)
        self.ask(page=PAGE.replace("</html>", '<a href="page/2">Next</a></html>'), code=6)

    def test_partial(self):
        for bad in (PAGE.replace("Closed", "Unknown"), PAGE.replace("Closed", " "),
                    PAGE.replace("<td>Example works</td>", "")):
            data = self.ask(page=bad)
            self.assertEqual(data["meta"]["total"], 4)
            self.assertEqual(data["meta"]["returned"], 3)
            self.assertTrue(data["meta"]["partial"])
            self.assertEqual(data["meta"]["skipped_count"], 1)
            self.assertEqual(data["meta"]["skipped"][0]["name"], "101")
            self.assertEqual(data["meta"]["skipped"][0]["group"], "Example Hill")
            self.ask("--trail", "101", page=bad, code=6)
            self.assertEqual(len(self.ask("--trail", "Kowhai", page=bad)["results"]), 2)
        self.ask(page=PAGE.replace("Open", "Unknown").replace("Closed", "Unknown"), code=6)
        self.ask(page=PAGE.replace(' colspan="3"', ''), code=6)
        out = io.StringIO()
        with patch.object(cli, "read", return_value=data), redirect_stdout(out):
            self.assertEqual(cli.main([]), 0)
        self.assertIn("Skipped 1", out.getvalue())
        self.assertIn("101", out.getvalue())

    def test_changes(self):
        self.ask(final=cli.URL + "/")
        self.ask(code=6, final=cli.URL + "/old")
        self.assertTrue(self.ask(page=PAGE.replace("2026", "2024"))["meta"]["over_30_days_old"])
        self.ask(page=PAGE.replace("</html>", '<link rel = "next"></html>'), code=6)
        self.ask(page=PAGE.replace("</html>", '<a rel="nofollow next" href="/p/2">More</a></html>'), code=6)
        self.ask(page="<template>" + PAGE.replace("</html>", "</template></html>"), code=6)
        for empty in (SAMPLE[:1], SAMPLE[:2]):
            data = self.ask(page=index(empty))
            self.assertEqual(data["results"], [])
            self.assertIn("No trails listed", data["meta"]["scope"])
        mixed = index(SAMPLE[:-2])
        self.assertEqual(len(self.ask(page=mixed)["results"]), 2)
        park = self.ask("--group", "Example Park", page=mixed)
        self.assertIn("No trails listed for Example Park", park["meta"]["scope"])
        self.assertFalse(park["results"])
        self.ask("--group", "unknown", page=mixed, code=2)
        self.ask(page=PAGE.replace("</tbody>", "Unable to load</tbody>"), code=6)
        for page in ("", PAGE[:-8], index([]),
                     index(SAMPLE + SAMPLE[-1:]), PAGE.replace("Current Status", "Grade"),
                     PAGE.replace("2026", "2027"),
                     PAGE.replace('colspan="3"', 'colspan="2"'), PAGE.replace("</tr>", "", 1),
                     PAGE.replace("</html>", '<a href="?page=2">Next</a></html>')):
            with self.subTest(page=page[:30]):
                self.ask(page=page, code=6)

    def test_errors(self):
        for field in ("--trail", "--group", "--label", "--note"):
            self.ask(field, "missing", code=2)
            self.ask(field, " ", code=2)
        refusal = cli.nzfetch.UnexpectedReply("HTTP 405")
        refusal.status = 405
        self.ask(page=refusal, code=4)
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



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("trail tests failed")
    report["checks"].append("trail fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
