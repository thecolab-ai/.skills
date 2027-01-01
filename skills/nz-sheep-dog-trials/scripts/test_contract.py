#!/usr/bin/env python3
"""Check NZSDTA centre listings without network access."""
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
PAGE = "".join(DATA["centre"])
NOTES = "".join(DATA["notes"])
CENTRE = "wairarapa-shb"


class Checks(unittest.TestCase):
    def ask(self, *args, page=PAGE, changes=NOTES, code=0):
        slug, name, _ = cli.CENTRES[CENTRE]
        with patch.dict(cli.CENTRES, {CENTRE: (slug, name, 2)}), \
                patch.object(cli, "fetch", side_effect=[page, changes]):
            data = cli.read([*args, "--json"])
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(data.get("error", {}).get("code", 0), code)
        if code:
            self.assertEqual(data["results"], [])
        return data

    def test_calendar(self):
        data = self.ask(CENTRE, "--club", "MARTINBOROUGH")
        self.assertEqual(data["results"], [{"listing": "Martinborough CC 20/21 March 2027"}])
        meta = data["meta"]
        self.assertEqual(meta["year"], 2027)
        self.assertIsNone(meta["updated_at"])
        self.assertTrue(meta["partial"])
        self.assertTrue(meta["paging_complete"])
        self.assertEqual(meta["total"], 2)
        self.assertEqual(meta["returned"], 1)
        self.assertIn("20th & 21st March 2027", meta["national_notices"][0])
        self.assertTrue(meta["notices_retrieved_at"].endswith("Z"))
        self.assertEqual(self.ask(CENTRE)["results"][0]["listing"], "Tinui CC 30 /31 January 2027")

    def test_changes(self):
        for old, new in [("WAIRARAPA", "WAIRAU"),
                         ("stylablebutton-label", "hidden"), ("</html>", ""),
                         ("</html>", '<a rel="next"></a></html>')]:
            with self.subTest(old=old):
                self.ask(CENTRE, page=PAGE.replace(old, new, 1), code=6)
        self.ask(CENTRE, page="", code=6)
        self.ask(CENTRE, page=PAGE.replace("</html>", "<h1>Under maintenance</h1></html>"), code=6)
        self.ask(CENTRE, page=PAGE.replace("2027", "2026"), code=6)
        self.ask(CENTRE, changes=NOTES.replace(DATA["notes"][3], ""), code=6)
        self.ask(CENTRE, changes=NOTES.replace(DATA["notes"][3], "Error"), code=6)
        self.ask(CENTRE, changes=NOTES.replace("Martinborough", "Unavailable"), code=6)
        self.ask(CENTRE, changes=NOTES.replace("DATE CHANGES", "OTHER"), code=6)
        self.ask(CENTRE, changes="", code=6)

    def test_notice_uses_different_club_suffix(self):
        changes = NOTES.replace("Martinborough CC", "Martinborough CDTC")
        args = [CENTRE, "--club", "Martinborough CDTC"]
        data = self.ask(*args, changes=changes)
        self.assertIn("Martinborough CDTC", data["meta"]["national_notices"][0])
        self.assertEqual(data["meta"]["returned"], 1)
        self.assertIn("Martinborough CC", data["results"][0]["listing"])
        self.assertEqual(data["meta"]["matching_notices"], data["meta"]["national_notices"])
        self.ask(*args, changes=cli.nzfetch.FetchError("down"), code=5)

    def test_centre_and_notice_filters(self):
        self.assertEqual(cli.centre_key("Hāwke’s Bay"), "hawkes-bay")
        data = self.ask("Wairarapa–SHB", "--club", "Tīnui")
        self.assertIn("Tinui", data["results"][0]["listing"])
        self.assertEqual(data["meta"]["matching_notices"], [])
        otago = (ROOT / "tests/fixtures/otago.html").read_text()
        changes = NOTES.replace("Martinborough CC", "Millers Flat CDC")
        with patch.object(cli, "fetch", side_effect=[otago, changes]):
            data = cli.read(["Otago", "--club", "Miller’s Flat"])
        self.assertEqual(data["results"], [])
        self.assertIn("Millers Flat", data["meta"]["matching_notices"][0])

    def test_full_centre_name(self):
        for centre in ("Wairarapa & Southern Hawke’s Bay", "Wairarapa and Southern Hawke's Bay",
                       "Wairarapa/Southern Hawkes Bay"):
            self.assertEqual(self.ask(centre)["meta"]["centre"], CENTRE)

    def test_notice_reason_is_not_an_outage(self):
        changes = NOTES.replace("now running", "cancelled, venue unavailable")
        data = self.ask(CENTRE, "--club", "Martinborough", changes=changes)
        self.assertIn("venue unavailable", data["meta"]["matching_notices"][0])
        for outage in ("HTTP 503 Service Unavailable", "This site is under maintenance"):
            self.ask(CENTRE, changes=NOTES.replace("Martinborough", outage), code=6)

    def test_skipped_labels_and_notices(self):
        for old, new in [("2027", "2026"), ("Tinui", "Other"), ('aria-label="Tinui', 'old="Tinui')]:
            page = PAGE.replace(old, new, 1)
            data = self.ask(CENTRE, page=page)
            self.assertEqual(data["meta"]["total"], 2)
            self.assertEqual(data["meta"]["skipped_count"], 1)
            self.assertIn("Tinui", data["meta"]["skipped"][0])
            self.assertEqual(len(data["results"]), 1)
            self.assertIn("Martinborough", data["results"][0]["listing"])
            self.ask(CENTRE, "--club", "Tinui", page=page, code=6)
        changes = NOTES.replace(DATA["notes"][3], 'data-testid="richTextElement"><img></div>' + DATA["notes"][3])
        data = self.ask(CENTRE, changes=changes)
        self.assertEqual(data["meta"]["skipped"], ["national notice #1"])
        self.assertEqual(data["meta"]["notices_count"], 1)
        self.ask(CENTRE, changes=NOTES.replace("Martinborough", "Service unavailable"), code=6)

    def test_failures(self):
        self.ask("unknown", code=2)
        self.ask(CENTRE, "--club", "unknown", code=2)
        self.ask(CENTRE, "--club", "   ", code=2)
        self.ask(CENTRE, page=cli.nzfetch.Blocked("wall"), code=4)
        self.ask(CENTRE, changes=cli.nzfetch.FetchError("down"), code=5)
        err = self.ask(CENTRE, changes=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
        self.assertEqual(err["error"]["retry_after"], "30")


def passed():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output).run(suite)
    if not result.wasSuccessful():
        print(output.getvalue())
    return result.wasSuccessful() and result.testsRun > 0


def check_empty():
    from contextlib import redirect_stdout

    for region in ("otago", "canterbury", "north-otago"):
        centre = (ROOT / "tests/fixtures" / (region + ".html")).read_text()
        url = cli.BASE + cli.CENTRES[region][0]
        for flags in (["--json"], []):
            replies = [(centre.encode(), "text/html", url), (NOTES.encode(), "text/html", cli.NOTICES)]
            with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), redirect_stdout(io.StringIO()) as out:
                assert cli.main([region, *flags]) == 0, out.getvalue()
            assert "none listed" in out.getvalue().lower()
            if flags:
                data = json.loads(out.getvalue())
                assert data["results"] == [] and data["meta"]["source_url"] == url
                assert data["meta"]["national_notices"] and data["meta"]["retrieved_at"]
        truncated = "\n".join(centre.splitlines()[:2] + ["</html>"])
        for bad in (truncated, centre.replace("Championships", "Unavailable"), centre.replace("2026", "2025")):
            with patch.object(cli, "fetch", side_effect=[bad, NOTES]):
                assert cli.read([region])["error"]["code"] == 6
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(centre.encode(), "text/html", cli.BASE)):
            assert cli.read([region])["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("trial tests failed")
    report["checks"].append("trial fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
