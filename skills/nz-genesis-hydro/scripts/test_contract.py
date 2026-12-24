#!/usr/bin/env python3
"""Check Genesis measurement semantics and times without network access."""
from datetime import datetime, timezone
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
    def ask(self, *args, page=PAGE, code=0):
        response = page if isinstance(page, Exception) else (page, None, None)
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
                         (ITEMS[-1].encode(), b""), (b".663", b""), (b"Reduced Level", b"Flow"),
                         (b"12:20:00", b"13:20:00"), (b".663", b"NaN")]:
            self.ask(page=PAGE.replace(old, new), code=6)
        self.ask(page=b"", code=6)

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
