#!/usr/bin/env python3
"""Check DOC hunting ballot notices without network access."""
from datetime import datetime
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))


class Checks(unittest.TestCase):
    def ask(self, area=None, *, index=SAMPLE["index"], page=SAMPLE["blue"], code=0,
            now=datetime(2026, 12, 24)):
        args = [] if area is None else ["--area", area]
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli, "fetch_text", side_effect=[index, page]) as fetch:
            clock.now.return_value = now
            data = cli.read([*args, "--json"])
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(data.get("error", {}).get("code", 0), code)
        for call in fetch.call_args_list:
            self.assertTrue(call.args[0] == cli.URL or call.args[0].startswith(cli.URL + "ballot-hunting?ballot="))
        if code:
            self.assertEqual(data["results"], [])
        return data

    def test_notices(self):
        self.assertEqual(self.ask()["meta"]["total"], 7)
        data = self.ask("BLUE")
        self.assertIn("$11.50", data["meta"]["area_notes"][2])
        future, current, closed = data["results"]
        self.assertEqual(future["posted_status"], "Upcoming")
        self.assertEqual(current["details"]["Draw date"], "Tue 5 Jan 2027")
        self.assertFalse(current["listed_deadline_passed"])
        self.assertTrue(self.ask("blue", now=datetime(2027, 1, 1))["results"][1]["listed_deadline_passed"])
        self.assertEqual(closed["details"]["Applicant success rate"], "72%")
        data = self.ask("Wānaka", page=SAMPLE["wanaka"])
        self.assertEqual(data["results"][0]["details"]["Book left-overs until"], "Sun 11 Apr 2027")
        marked = self.ask("Wanaka", index=SAMPLE["index"].replace("Wanaka", "Wānaka"),
                          page=SAMPLE["wanaka"].replace("Wanaka", "Wānaka"))
        self.assertEqual(marked["meta"]["area"], "Wānaka roar")
        self.ask("wanaka", index=SAMPLE["index"].replace("Wanaka", "Wānaka", 1), page=SAMPLE["wanaka"])
        data = self.ask("Murihiku", page=SAMPLE["murihiku"])
        self.assertEqual(data["results"][0]["details"]["Cost"], "Free")
        self.assertIn("$11.50", data["meta"]["area_notes"][2])
        row = self.ask("Catlins", page=SAMPLE["catlins"])["results"][0]
        self.assertEqual(row["details"]["# of applications"], "0")
        self.assertIn("Winners drawn", row["posted_status"])

    def test_index(self):
        rows = self.ask()["results"]
        self.assertEqual([r["listed_blocks"] for r in rows], [23, 26, 14, 5, 20, 10, None])
        broken = SAMPLE["index"].replace('Ballot: Catlins', 'Ballot: CAT', 1)
        data = self.ask(index=broken)
        self.assertEqual(data["meta"]["skipped_count"], 1)
        self.assertIn("Catlins roar", data["meta"]["skipped"][0])
        self.assertEqual(len(data["results"]), 6)
        with patch.object(cli, "fetch_text", return_value=broken), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main([]), 0)
        self.assertIn("Skipped 1", out.getvalue())
        self.assertIn("23 listed blocks", out.getvalue())
        self.assertIn("block count unlisted", out.getvalue())
        self.ask("Catlins", index=broken, code=6)
        self.assertEqual(len(self.ask("blue", index=broken)["results"]), 3)
        self.ask(index=SAMPLE["index"].split("</a>", 1)[1], code=6)
        self.ask(index=SAMPLE["index"].replace("/ballot-hunting", "/other"), code=6)

    def test_conflicting_index(self):
        index = SAMPLE["index"]
        first = index.split("</a>", 1)[0]
        repeated = first.replace("23 blocks", "99 blocks") + "</a>" + index
        data = self.ask(index=repeated)
        self.assertEqual(data["meta"]["skipped_count"], 2)
        self.assertNotIn("Blue Mountains", [r["area"] for r in data["results"]])
        self.ask("blue", index=repeated, code=6)
        # Different labels pointing to a single destination are also ambiguous.
        paths = [r["url"].split("?ballot=")[1] for r in self.ask()["results"]]
        shared = index.replace(paths[1], paths[0])
        self.assertEqual(len(self.ask(index=shared)["results"]), 5)
        self.ask("blue", index=shared, code=6)

    def test_conflicting_notices(self):
        page = SAMPLE["blue"].replace("February 27 ballot", "March 27 ballot")
        data = self.ask("blue", page=page)
        self.assertEqual([r["posted_status"] for r in data["results"]], ["Closed"])
        self.assertEqual(data["meta"]["skipped_count"], 2)

    def test_partial(self):
        for old, new in [('Apply:', 'Apply from:'), ('Status:', 'Missing'), ('Upcoming', ''),
                         ('Fri 1 Jan', 'Mon 1 Jan'), ('Tue 5 Jan 2027', 'Fri 5 Mar 2027'),
                         ('hunting-party-heading', 'changed'), ('role="alert"', ''), ('doc-block-details', '')]:
            with self.subTest(old=old):
                data = self.ask("blue", page=SAMPLE["blue"].replace(old, new, 1))
                self.assertEqual(len(data["results"]), 2)
                self.assertEqual(data["meta"]["skipped_count"], 1)
                self.assertIn("Blue Mountains", data["meta"]["skipped"][0])
                self.assertEqual(data["results"][-1]["posted_status"], "Closed")
        self.ask("blue", page=SAMPLE["blue"].replace("Status:", "Missing"), code=6)
        data = self.ask("blue", page=SAMPLE["blue"].replace(" - Sun", " – Sun"))
        self.assertIn(" – ", data["results"][0]["details"]["Apply"])

    def test_changes(self):
        for old, new in [('$11.50', '$'), ('</html>', ''), ('Page OK', 'Liquid error')]:
            with self.subTest(old=old):
                self.ask("blue", page=SAMPLE["blue"].replace(old, new, 1), code=6)
        self.ask(index="", code=6)
        self.ask("blue", page=SAMPLE["blue"].split("</ul>")[0] + "</ul></html><!-- Page OK -->", code=6)
        self.ask(index='<a rel="next">' + SAMPLE["index"], code=6)
        self.ask(index="<link rel = 'next' href='/more'>" + SAMPLE["index"], code=6)
        next_page = '<a rel="nofollow next" href="/notices/2">More</a>'
        self.ask(index=next_page + SAMPLE["index"], code=6)
        self.ask("blue", page=next_page + SAMPLE["blue"], code=6)
        self.ask("blue", page=SAMPLE["wanaka"], code=6)

    def test_errors(self):
        for arg in ("zzz", "roar", " "):
            self.ask(arg, code=2)
        self.ask(index=cli.nzfetch.Blocked("wall"), code=4)
        self.ask("blue", page=cli.nzfetch.FetchError("down"), code=5)
        err = self.ask(index=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
        self.assertEqual(err["error"]["retry_after"], "30")


def passed():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output).run(suite)
    if not result.wasSuccessful():
        print(output.getvalue())
    return result.wasSuccessful() and result.testsRun > 0


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


from datetime import datetime as DateTime, timezone as UTCZone
assert DateTime(2026, 12, 31, 11, tzinfo=UTCZone.utc).astimezone(cli.NZ).isoformat() == "2027-01-01T00:00:00+13:00"


def check_redirects():
    url = cli.areas(SAMPLE["index"])[0]["Blue Mountains"]["url"]
    canonical = url.replace("hunting?", "hunting/?")
    for final in (canonical, canonical.split("?")[0], canonical + "&ballot=other", cli.URL):
        replies = [(SAMPLE["index"].encode(), "text/html", cli.URL), (SAMPLE["blue"].encode(), "text/html", final)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            result = cli.read(["--area", "blue"])
        if final == canonical:
            assert len(result["results"]) == 3
        else:
            assert result["error"]["code"] == 6 and "Redirect" in result["error"]["message"]


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("ballot tests failed")
    report["checks"].append("ballot fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
