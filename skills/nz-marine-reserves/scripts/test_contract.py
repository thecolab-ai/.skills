#!/usr/bin/env python3
"""Offline checks for DOC's map layer, pagination and JSON replies."""
import contextlib
import copy
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)
ROWS = SAMPLE["features"]
PAGES = [SAMPLE["layer"], {"count": 2}, {"features": ROWS[:1], "exceededTransferLimit": True},
         {"features": ROWS[1:]}]


class Checks(unittest.TestCase):
    def run_cli(self, replies, *args, code=0):
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_json", side_effect=replies) as get, \
                patch.object(cli, "datetime", wraps=datetime) as clock, contextlib.redirect_stdout(out):
            clock.now.return_value = NOW
            self.assertEqual(cli.main(list(args)), code, out.getvalue())
        payload = json.loads(out.getvalue())
        self.queries = [parse_qs(urlsplit(c.args[0]).query) for c in get.call_args_list]
        self.assertEqual(payload["meta"]["source_url"], cli.LAYER)
        self.assertTrue(payload["meta"]["retrieved_at"].endswith("Z"))
        if code:
            self.assertEqual(payload["error"]["code"], code)
            self.assertEqual(payload["results"], [])
        return payload

    def test_paged(self):
        data = self.run_cli(PAGES, "--bbox", "174,-37,175,-36", "--json")
        self.assertEqual([q["resultOffset"] for q in self.queries[2:]], [["0"], ["1"]])
        self.assertEqual(self.queries[1]["geometryType"], ["esriGeometryEnvelope"])
        self.assertEqual(data["meta"]["total"], 2)
        self.assertEqual(data["meta"]["missing_area_count"], 1)
        self.assertTrue(data["meta"]["latest_data"].startswith("2026-12-22T17:22:03"))
        extension, reserve = data["results"]
        self.assertIsNone(extension["recorded_area_ha"])
        self.assertEqual(extension["start_date"], "2025-10-25")
        self.assertEqual((reserve["napalis_id"], reserve["recorded_area_ha"]), (2797331, 547))
        self.assertEqual(cli.fold("Tāwharanui"), ["tawharanui"])

    def test_geojson(self):
        ring = [[174, -36], [175, -36], [174, -37], [174, -36]]
        feature = {"type": "Feature", "properties": {"OBJECTID": 17890, "NaPALIS_ID": 2797331},
                   "geometry": {"type": "Polygon", "coordinates": [ring]}}
        args = ["--point", "174.8", "-36.26", "--format", "geojson"]
        pages = [PAGES[0], {"count": 1}, PAGES[-1], {"type": "FeatureCollection", "features": [feature]}]
        data = self.run_cli(pages, *args)
        self.assertEqual(self.queries[1]["geometry"], ["174.8,-36.26"])
        self.assertEqual(self.queries[-1]["outSR"], ["4326"])
        self.assertEqual(data["features"][0]["properties"]["napalis_id"], 2797331)
        self.assertEqual(data["type"], "FeatureCollection")
        ring.pop()
        self.run_cli(pages, *args, code=6)
        pages[-1]["features"] = []
        self.run_cli(pages, *args, code=6)

    def test_bad_inputs(self):
        for args in (["--point", "nan", "-39"], ["--point", "12", "170"], ["--bbox", "2,1,1,2"],
                     ["--name", "??"], ["--unknown"]):
            self.run_cli([], *args, "--json", code=2)
        self.run_cli(PAGES, "--name", "nowhere", "--json", code=2)
        self.run_cli([PAGES[0], {"count": 0}], "--point", "174", "-39", "--json", code=2)

    def test_source_changes(self):
        stale = copy.deepcopy(PAGES[0])
        stale["editingInfo"]["dataLastEditDate"] = 0
        changed = copy.deepcopy(PAGES)
        del changed[2]["features"][0]["attributes"]["Recorded_Area"]
        for replies in ([stale], [dict(PAGES[0], fields=[])], PAGES[:1] + [{"count": 0}], changed,
                        PAGES[:2] + [PAGES[-1]], PAGES[:3] + [PAGES[2]], [{"error": {"code": 400}}]):
            self.run_cli(replies, "--json", code=6)

    def test_outages(self):
        self.run_cli([cli.nzfetch.Blocked("wall")], "--json", code=4)
        self.run_cli([cli.nzfetch.FetchError("timeout")], "--json", code=5)
        err = self.run_cli([cli.nzfetch.RateLimited("429", retry_after="12")], "--format", "geojson", code=4)
        self.assertEqual(err["error"]["retry_after"], "12")


def passed():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output).run(suite)
    if not result.wasSuccessful():
        print(output.getvalue())
    return result.wasSuccessful() and result.testsRun > 0


if __name__ == "__main__":
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("DOC layer fixtures failed")
    report["checks"].append("DOC layer fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
