#!/usr/bin/env python3
"""Check Genesis measurement semantics and times without network access."""
from datetime import datetime, timezone
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
ITEMS = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
PAGE = ("<Hilltop>" + "".join(ITEMS) + "</Hilltop>").encode()
COUNTS = {
    "Tongariro": {"Rainfall": 1, "Flow": 1, "Reduced Level": 1},
    "Waikaremoana": {"Rainfall": 1, "Flow": 1, "Reduced Level": 1},
    "Tekapo": {"Spill Flow": 1, "Reduced Level": 1},
}
NOW = datetime(2026, 12, 23, 11, 30, tzinfo=timezone.utc)


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


class Checks(unittest.TestCase):
    def ask(self, *args, page=PAGE, code=0, final=cli.URL):
        response = page if isinstance(page, Exception) else (page, None, final)
        with patch.object(cli, "datetime", Clock), patch.object(cli, "SCHEMES", COUNTS), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=[response]):
            data = cli.read([*args, "--json"])
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(data.get("error", {}).get("code", 0), code)
        if code:
            self.assertEqual(data["results"], [])
        return data

    def test_summary(self):
        data = self.ask("--scheme", "tekapo")
        self.assertEqual(data["meta"]["total"], 8)
        self.assertEqual(data["meta"]["unknown_or_stale"], 1)
        level, spill = data["results"]
        self.assertEqual((level["measured_at"], level["last_hour"]), ("2026-12-24", 709.475))
        self.assertEqual(spill["measured_at"], "2026-12-24T00:20:00+13:00")
        self.assertEqual(spill["seven_day_max"], 23.942)
        self.assertEqual(spill["last_hour"], 0)
        rain, = self.ask("--kind", "rain", "--site", "onepoto")["results"]
        self.assertEqual(rain["seven_day_total"], 5.6)
        self.assertNotIn("seven_day_max", rain)
        self.assertEqual(self.ask("--site", "Wāiouru")["results"][0]["last_hour"], 0.663)

    def test_times(self):
        zone = cli.NZ
        self.assertEqual(cli.stamp("1/06/2026 12:05:00 p.m.", zone)[0], "2026-06-01T12:05:00+12:00")
        for day in ("5/04/2026", "27/09/2026"):
            self.assertIsNone(cli.stamp(day + " 2:10:00 a.m.", zone)[1])
        for day in (b"23", b"25"):
            data = self.ask("--kind", "rain", page=PAGE.replace(ITEMS[1].encode(), ITEMS[1].encode().replace(b"24/12", day + b"/12")))
            self.assertIn("warning", data["meta"])
            self.assertIn("stale", data["results"][0]["freshness"])

    def test_integrity(self):
        for old, new in [(b"<Hilltop>", b'<Hilltop next="2">'), (b"</Hilltop>", b""),
                         (ITEMS[-1].encode(), b""), (b"Reduced Level", b"Flow")]:
            self.ask(page=PAGE.replace(old, new), code=6)
        self.ask(page=b"", code=6)
        self.ask(page=b'<?xml version="1.0" encoding="unknown-xyz"?>' + PAGE, code=6)
        self.ask(final=cli.URL + "#summary")
        self.ask(final=cli.URL.replace("SummaryTable", "Archive"), code=6)

    def test_published_names(self):
        for label in ("‘Moawhango–River at Wāiouru’", "Moawhango at Waiouru"):
            row, = self.ask("--scheme", "Tongariro", "--site", label, "--kind", "FLOW")["results"]
            self.assertEqual(row["site"], "Moawhango R. at Waiouru")
        level, = self.ask("--scheme", "Takapō", "--site", "Lake Takapō")["results"]
        self.assertEqual(level["site"], "Lake Tekapo")
        for raw, title in (("Whanganui R. at Below Piriaka", "Whanganui River below Piriaka"),
                           ("Tongariro R. at D/S Poutu Intake", "Tongariro River at Poutū Intake"),
                           ("Tongariro R. at D/S Poutu Intake", "Downstream Poutū"),
                           ("Okupata Str. at D/S Intake", "Okupata Stream at downstream intake")):
            page = PAGE.replace(b"Moawhango R. at Waiouru", raw.encode())
            self.assertEqual(self.ask("--site", title, page=page)["results"][0]["site"], raw)

    def test_turbidity(self):
        data = self.ask("--site", "Poutū", "--kind", "turbidity")
        row, = data["results"]
        self.assertIsNone(row["unit"])
        self.assertIn("turbidity unit", data["meta"]["note"])
        self.assertEqual((row["last_hour"], row["seven_day_max"]), (4.134, 4197))
        self.assertEqual(row["maximum_at"], "2026-12-23T21:25:00+13:00")
        partial = self.ask("--kind", "turbidity", page=PAGE.replace(b".663", b"NaN"))
        with patch.object(cli, "read", return_value=partial), redirect_stdout(io.StringIO()) as out, \
                redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.main(["--kind", "turbidity"]), 0)
        self.assertIn("unit=unknown", out.getvalue())
        self.assertIn("Moawhango R. at Waiouru", err.getvalue())
        self.ask("--kind", "turbidity", page=PAGE.replace(ITEMS[0].encode(), b""), code=6)

    def test_okupata_titles(self):
        site = "Okupata Str. at D/S Intake"
        page = PAGE.replace(b"Moawhango R. at Waiouru", site.encode())
        for title in ("Okupata at Downstream Intake", "Okupata Steam at Downstream Intake"):
            with self.subTest(title=title):
                row, = self.ask("--site", title, page=page)["results"]
                self.assertEqual(row["site"], site)

    def test_bad_value_cannot_hide_inventory_change(self):
        # Replace a lake with a duplicate flow gauge whose value cannot be read.
        bad = ITEMS[2].replace(".663", "NaN")
        for replacement in (bad, bad.replace("Waiouru", "Other"), bad.replace("Tongariro", "Other")):
            with self.subTest(replacement=replacement):
                self.ask(page=PAGE.replace(ITEMS[3].encode(), replacement.encode()), code=6)

    def test_isolated_bad_reading(self):
        for bad in (b"", b"NaN"):
            page = PAGE.replace(b".663", bad)
            data = self.ask(page=page)
            self.assertEqual(len(data["results"]), 7)
            self.assertTrue(data["meta"]["partial"])
            self.assertEqual(data["meta"]["skipped_count"], 1)
            self.assertEqual(data["meta"]["skipped"][0]["name"], "Moawhango R. at Waiouru")
            self.ask("--site", "Waiouru", page=page, code=6)
        page = PAGE.replace(b"12:20:00", b"13:20:00", 2)
        self.assertEqual(self.ask(page=page)["meta"]["skipped"][0]["name"], "Karikaringa 2")
        self.ask(page=PAGE.replace(b"LastHour", b"NewField"), code=6)

    def test_errors(self):
        for arg in ("zzz", " "):
            self.ask("--site", arg, code=2)
        self.ask("--scheme", "tekapo", "--kind", "rain", code=2)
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


if __name__ == "__main__":
    from cli import NZ, datetime
    assert datetime(2027, 1, 1, tzinfo=NZ).tzname() == "NZDT"
    assert datetime(2026, 7, 1, tzinfo=NZ).tzname() == "NZST"
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("hydrology tests failed")
    report["checks"].append("hydrology fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
