#!/usr/bin/env python3
"""Check public alert dates, overlapping distances and message integrity without network access."""
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
ROWS = SAMPLE["rows"]
DETAIL = dict(ROWS[-1], description=SAMPLE["excerpt"] + '<img alt="map" src="image.jpg">')


class Checks(unittest.TestCase):
    def ask(self, *args, listing=ROWS, detail=DETAIL, code=0):
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli, "fetch", side_effect=[listing, detail]) as fetch:
            clock.now.return_value = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
            data = cli.read([*args, "--json"])
            if fetch.call_count > 1:
                self.assertEqual(fetch.call_args.args[0], cli.BASE + "/303")
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(data.get("error", {}).get("code", 0), code)
        if code:
            self.assertEqual(data["results"], [])
        return data

    def test_index(self):
        data = self.ask("--km", "1166.4", "--region", "whanganui")
        self.assertEqual(data["meta"]["total"], 4)
        self.assertEqual(data["meta"]["latest_data"], "2026-12-23T17:19:53+13:00")
        self.assertEqual([x["id"] for x in data["results"]], [253, 254])
        second = data["results"][1]
        self.assertEqual((second["source_status"], second["alert_type"]), ("Notice", "Closed track"))
        self.assertIn("Open", second["title"])
        self.assertIsNone(self.ask("--km", "492")["results"][0]["to_km"])
        self.ask("--km", "493", code=2)

    def test_search(self):
        for query in ("Māngatepopo—Track", "closed track", "‘Track’ – Open"):
            row, = self.ask("--region", "Whānganui", "--search", query, "--km", "1160")["results"]
            self.assertEqual(row["id"], 254)
        self.assertEqual(self.ask("--search", "Partial closure")["results"][0]["id"], 303)
        for query in (" ’ ", "wilding pines"):
            self.ask("--search", query, code=2)

    def test_skipped_names_and_duplicates(self):
        broken = dict(ROWS[0], toKm=-3)
        listing = [broken, ROWS[1], ROWS[1], ROWS[2]]
        data = self.ask(listing=listing)
        self.assertEqual([r["id"] for r in data["results"]], [254])
        self.assertEqual(data["meta"]["skipped_count"], 3)
        self.assertIn("ID 142 Pakiri Beach", data["meta"]["note"])
        self.assertIn("ID 253", data["meta"]["skipped"][1])
        self.ask("--search", "Pakiri Beach", listing=listing, code=6)

    def test_detail(self):
        row, = self.ask("--id", "303")["results"]
        self.assertTrue(row["media_or_targets_omitted"])
        self.assertIn("wilding pines", row["message"])
        self.assertNotIn("<", row["message"])
        for update in ({"status": "Other"}, {"description": ""}, {"description": "<script>bad</script>"}):
            self.ask("--id", "303", detail=dict(DETAIL, **update), code=6)

    def test_incomplete(self):
        for listing in ({}, ROWS * 25, ROWS + ROWS, [None]):
            self.ask(listing=listing, code=6)
        for key, value in [("showEndDate", "2025-12-01 11:00:00"), ("toKm", -1),
                           ("lastEdited", "2026-10-12T10:00:00"), ("title", ""), ("status", None),
                           ("fromKm", float("nan")), ("lastEdited", "2027-01-01T10:00:00+13:00")]:
            self.ask(listing=[dict(ROWS[-1], **{key: value})], code=6)

    def test_mixed_date_formats(self):
        broken = dict(ROWS[0], showStartDate="2026-1-2 09:00:00")
        data = self.ask(listing=[broken, ROWS[1]])
        self.assertEqual([r["id"] for r in data["results"]], [253])
        self.assertIn("ID 142", data["meta"]["skipped"][0])
        self.assertTrue(data["meta"]["partial"])
        self.ask("--region", "Absent", listing=[broken, ROWS[1]], code=6)

    def test_partial_and_old(self):
        expired = dict(ROWS[0], showEndDate="2026-12-01 11:00:00")
        data = self.ask(listing=[None, expired, ROWS[1]])
        self.assertEqual(len(data["results"]), 2)
        self.assertIn("Skipped 1", data["meta"]["note"])
        self.assertIn("Alert IDs 142", data["meta"]["note"])

    def test_errors(self):
        for option, value in [("--region", "absent"), ("--region", " "), ("--km", "NaN"), ("--id", "7")]:
            self.ask(option, value, code=2)
        self.ask(listing=cli.nzfetch.Blocked("wall"), code=4)
        self.ask("--id", "303", detail=cli.nzfetch.FetchError("down"), code=5)
        err = self.ask(listing=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
        self.assertEqual(err["error"]["retry_after"], "30")


def passed():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output).run(suite)
    if not result.wasSuccessful():
        print(output.getvalue())
    return result.wasSuccessful() and result.testsRun > 0


def check_empty_listing():
    from contextlib import redirect_stdout

    raw = (ROOT / "tests/fixtures/empty.json").read_bytes()
    for flags in (["--json"], []):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "application/json", cli.INDEX)), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main(flags) == 0
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and "error" not in data
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No alerts listed" in out.getvalue()
    for final in (cli.BASE, cli.BASE + "?count=0", cli.BASE + "/303?count=100", cli.INDEX + "&count=1"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "application/json", final)):
            assert cli.read([])["error"]["code"] == 6
    ambiguous = b'[{"alertId":1,' + json.dumps(ROWS[0]).encode()[1:] + b']'
    for body in (ambiguous, b"", b"{}", b"null", b"[null]"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", cli.INDEX)):
            assert cli.read([])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "application/json", cli.BASE + "/?count=100")):
        assert cli.read([])["meta"]["total"] == 0


if __name__ == "__main__":
    check_empty_listing()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("alert tests failed")
    report["checks"].append("alert fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
