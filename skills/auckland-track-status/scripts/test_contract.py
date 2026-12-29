#!/usr/bin/env python3
"""Check domain labels, batches and geometry without network access."""
from argparse import Namespace
from contextlib import redirect_stdout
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
LAYER, GEO = SAMPLE["layer"], SAMPLE["geo"]
WEB = SAMPLE["web"]
ATTRS = GEO["features"][0]["properties"]
IDS = dict(objectIdFieldName="OBJECTID", objectIds=[71])
PAGE = dict(features=[dict(attributes=ATTRS)])

FIXTURES = ROOT / "tests/fixtures"
EMPTY = json.loads((FIXTURES / "empty.json").read_text())


class Checks(unittest.TestCase):
    def test_macron_input(self):
        def where(text):
            return cli.selection(Namespace(name=text, park=None, bbox=None))["where"]

        self.assertEqual(where("Ko\u0304whai"), where("Kōwhai"))
        self.assertEqual(where("Kowhai"), where("Kōwhai"))
        self.assertIn("K[OŌ]WH[AĀ][IĪ]", where("Kōwhai"))
        self.assertEqual(where("Eve’s"), where("Eves"))
        self.assertIn("[''’]", where("Eve’s"))
        self.assertEqual(where("Zig–Zag"), where("Zig Zag"))
        self.assertIn("[ ‐‑‒–—―−-]" * 3, where("Alison Park – Waiheke"))
        for name, track in [("Whakatiwai", "Whakatīwai Track"), ("Eve’s", "Eve's Track"), ("Zig–Zag", "Zig-Zag")]:
            page = dict(features=[dict(attributes=dict(ATTRS, TRACKNAME=track))])
            row, = self.ask([LAYER, WEB, IDS, page], "--name", name, "--park", "Waitākere")["results"]
            self.assertEqual(row["track"], track)

    def test_double_spaces_in_track_layer(self):
        for published in ("Cowes Bay  Road", "Sandy Bay  To Hekerua Track"):
            for name in (published, published.replace("  ", " ")):
                where = cli.selection(Namespace(name=name, park=None, bbox=None))["where"]
                self.assertIn(published.upper(), where)

    def test_published_null_name(self):
        page = dict(features=[dict(attributes=dict(ATTRS, TRACKNAME="<Null>"))])
        row, = self.ask([LAYER, WEB, IDS, page], "--name", "Null")["results"]
        self.assertIsNone(row["track"])
        self.ask([LAYER, WEB, IDS, page], "--name", "Clark", code=6)

    def test_partial_and_filter_checks(self):
        attrs = dict(ATTRS, TRACKNAME="<Null>", KAURIDIEBACK_TRACK=1, KAURIDIEBACK_MITIGATED=0)
        ids = dict(IDS, objectIds=[71, 72, 73])
        page = dict(features=[dict(attributes=attrs), {}, dict(attributes=dict(ATTRS, OBJECTID=73, STATUS="?"))])
        data = self.ask([LAYER, WEB, ids, page], "--park", "Waitakere")
        row, = data["results"]
        self.assertIsNone(row["track"])
        self.assertEqual((row["kauridieback_track"], row["kauridieback_mitigated"]), (1, 0))
        meta = data["meta"]
        self.assertTrue(meta["partial"])
        self.assertEqual((meta["skipped_count"], meta["returned"], meta["total"]), (2, 1, 3))
        self.assertCountEqual(meta["skipped"], ["OBJECTID 72", "OBJECTID 73"])
        with patch.object(cli, "lookup", return_value=data), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["--park", "Waitakere"]), 0)
        self.assertIn("skipped 2 segments", out.getvalue())
        self.assertIn("OBJECTID 72", out.getvalue())
        self.ask([LAYER, WEB, IDS, PAGE], "--name", "Piha", code=6)
        self.ask([LAYER, WEB, IDS, PAGE], "--park", "Eskdale", code=6)
        good = GEO["features"][0]
        bad = dict(good, properties=dict(ATTRS, OBJECTID=72), geometry=None)
        geo = dict(GEO, features=[good, bad])
        data = self.ask([LAYER, WEB, dict(IDS, objectIds=[71, 72]), geo], "--name", "Clark", "--format", "geojson")
        self.assertEqual(data["meta"]["skipped"], ["OBJECTID 72"])
        self.assertEqual(len(data["features"]), 1)

    def test_short_index(self):
        self.ask([LAYER, WEB, dict(IDS, count=2), PAGE], "--name", "Clark Bush", code=6)

    def ask(self, pages, *args, code=0):
        out = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
                patch.object(cli, "fetch_json", side_effect=pages):
            clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
            result = cli.main([*args, "--json"])
        data = json.loads(out.getvalue())
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(result, code, data.get("error"))
        if code:
            self.assertEqual(data["results"], [])
        return data

    def test_old_layer(self):
        old = dict(LAYER, editingInfo={"dataLastEditDate": 1760000000000})
        data = self.ask([old, WEB, IDS, PAGE], "--name", "Clark Bush")
        self.assertIn("Stale", data["meta"]["warning"])

    def test_records(self):
        second = dict(features=[dict(attributes=dict(ATTRS, OBJECTID=72, STATUS="Open pending closure"))])
        with patch.object(cli, "BATCH", 1):
            data = self.ask([LAYER, WEB, dict(IDS, objectIds=[72, 71]), PAGE, second], "--name", "Clark Bush")
        self.assertEqual(data["meta"]["total"], 2)
        first, last = data["results"]
        self.assertEqual(first["access"], "Temporarily closed pending repairs")
        self.assertEqual(first["legend"], "Temporarily closed")
        self.assertEqual(last["access"], "Open track - pending closure")
        self.assertEqual(last["legend"], "Open track")
        self.assertFalse(last["excluded_by_map_filter"])
        self.assertTrue(data["meta"]["paging_complete"])

    def test_filtered(self):
        for status in (None, "Closed Dieback", "Permanent"):
            page = dict(features=[dict(attributes=dict(ATTRS, STATUS=status))])
            row = self.ask([LAYER, WEB, IDS, page], "--park", "Waitakere")["results"][0]
            self.assertTrue(row["excluded_by_map_filter"])
            self.assertIsNone(row["legend"])
            self.assertEqual(row["status_code"], status)
        self.ask([LAYER, {"operationalLayers": []}], "--name", "Piha", code=6)

    def test_geo(self):
        args = ["--bbox", "174.6,-36.91,174.61,-36.9", "--format", "geojson"]
        data = self.ask([LAYER, WEB, IDS, GEO], *args)
        self.assertEqual(data["features"][0]["geometry"], GEO["features"][0]["geometry"])
        for bad in [dict(GEO, crs={}), dict(GEO, features=[dict(GEO["features"][0], geometry={})])]:
            self.ask([LAYER, WEB, IDS, bad], *args, code=6)

    def test_integrity(self):
        for page in [dict(features=[]), dict(PAGE, exceededTransferLimit=True),
                     dict(features=[dict(attributes=dict(ATTRS, OBJECTID=2))]),
                     dict(features=[dict(attributes=dict(ATTRS, STATUS="bad"))])]:
            self.ask([LAYER, WEB, IDS, page], "--name", "Clark Bush", code=6)
        for layer in [dict(LAYER, fields=[]), dict(LAYER, editingInfo={"dataLastEditDate": None}),
                      dict(LAYER, serviceItemId="unknown")]:
            self.ask([layer], "--name", "Clark Bush", code=6)
        for bad in ({"objectIds": []}, dict(EMPTY, count=1), dict(EMPTY, nextPage=2)):
            self.ask([LAYER, WEB, bad], "--name", "absent", code=6)
        self.ask([LAYER, WEB, dict(IDS, objectIds=[2, 2])], "--name", "Clark Bush", code=6)

    def test_failures(self):
        for term in ["", " ", "wild%", "a_b", "a"]:
            self.ask([], "--name", term, code=2)
        self.ask([LAYER, {"error": {"code": 503}}], "--name", "Clark Bush", code=5)
        self.ask([cli.nzfetch.Blocked("wall")], "--name", "Clark Bush", code=4)
        self.ask([cli.nzfetch.FetchError("down")], "--name", "Clark Bush", code=5)
        err = self.ask([cli.nzfetch.RateLimited("429", retry_after="30")], "--name", "Clark Bush", code=4)
        self.assertEqual(err["error"]["retry_after"], "30")


def passed():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output).run(suite)
    if not result.wasSuccessful():
        print(output.getvalue())
    return result.wasSuccessful() and result.testsRun > 0


def check_empty():
    for flags in (["--json"], []):
        args = ["--name", "absent"] + flags
        with patch.object(cli, "fetch_json", side_effect=[LAYER, WEB, EMPTY]), redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


def check_redirects():
    layer = cli.LAYER
    url = layer + "/query?f=json&where=1%3D0"
    canonical = layer + "/query/?where=1=0&f=json"
    body = (FIXTURES / "empty.json").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = body, "application/json", canonical
        assert cli.fetch_json(url) == EMPTY
        for final in (layer + "/query", layer + "/query?f=json", url.replace("1%3D0", "1%3D1"),
                      url.replace("/query", "/other"), url + "&where=1%3D1"):
            fetch.return_value = body, "application/json", final
            with unittest.TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_json(url)
        for bad in (b"", b"Maintenance", b'{"nextPage":2}'):
            fetch.return_value = bad, "application/json", url
            with unittest.TestCase().assertRaises(ValueError):
                cli.fetch_json(url)


if __name__ == "__main__":
    check_redirects()
    check_empty()
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("track tests failed")
    report["checks"].append("track fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
