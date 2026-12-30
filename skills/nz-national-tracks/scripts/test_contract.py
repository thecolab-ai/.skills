#!/usr/bin/env python3
"""Check domain labels, batches and geometry without network access."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import unittest
from argparse import Namespace
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
LAYER, GEO = SAMPLE["layer"], SAMPLE["geo"]
ATTRS = GEO["features"][0]["properties"]
IDS = dict(objectIdFieldName="OBJECTID", objectIds=[20711])
PAGE = dict(features=[dict(attributes=ATTRS)])


class Checks(unittest.TestCase):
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

    def test_records(self):
        second = dict(features=[dict(attributes=dict(ATTRS, OBJECTID=20712, DogAccess=None))])
        with patch.object(cli, "BATCH", 1):
            data = self.ask([LAYER, dict(IDS, objectIds=[20712, 20711]), PAGE, second], "--name", "Milford")
        self.assertEqual(data["meta"]["total"], 2)
        first, last = data["results"]
        self.assertEqual(first["DogAccess"], "Dogs NOT Allowed")
        self.assertEqual(first["Walk"], "Short Walk")
        self.assertEqual(first["Bike"], "Unknown")
        self.assertIsNone(last["DogAccess"])
        self.assertTrue(data["meta"]["paging_complete"])

    def test_macron(self):
        names = ["Whangārei", "Whanga\u0304rei"]
        queries = [cli.selection(Namespace(name=n, bbox=None)) for n in names]
        self.assertEqual(queries[0], queries[1])
        self.assertEqual(queries[0], cli.selection(Namespace(name="Whangarei", bbox=None)))
        self.assertIn("WH[AĀ]NG[AĀ]R[EĒ][IĪ]", queries[0]["where"])

    def test_literal_names(self):
        self.assertIn("R[AĀ]GN[AĀ]RÖK", cli.selection(Namespace(name="Ragnarök", bbox=None))["where"])
        for name in ("Giant Kauri Stump Walk, Omahuta", "Cass Lagoon Saddle Track: Coral Lynn Rd",
                     "Harrison Reserve Tk, Opua", "Top/Clymo Tks, Tongariro Forest",
                     "Huck Yeah!", '"Bing" property development', "Martin's Creek Track #1",
                     "River Access @ Ba Boundary Easement Tat", "SH5 – Green Lake turnoff",
                     "Mt\u00a0Patriarch Route", "Abel Tasman Inland Trk [H'oakes-Porters]"):
            with self.subTest(name=name):
                where = cli.selection(Namespace(name=name, bbox=None))["where"]
                self.assertIn("UPPER(Name) LIKE", where)
                self.assertIn("UPPER(MainTrail) LIKE", where)
                if "[" in name:
                    self.assertIn("[[]", where)
                page = dict(features=[dict(attributes=dict(ATTRS, Name=name))])
                self.assertEqual(self.ask([LAYER, IDS, page], "--name", name)["results"][0]["Name"], name)

    def test_matching(self):
        for name in ("Bell’s—Track", "Bēlls Track", "Bell's Track"):
            attrs = dict(ATTRS, MainTrail="Bell's Track", Description="Events only")
            other = dict(ATTRS, Name="Bell and Sons Track", OBJECTID=5)
            page = dict(features=[dict(attributes=a) for a in (attrs, other)])
            result = self.ask([LAYER, dict(IDS, objectIds=[20711, 5]), page], "--name", name)
            row, = result["results"]
            self.assertEqual(row["Description"], "Events only")
            self.assertEqual(row["ManagedBy"], "Department of Conservation")
            self.assertEqual(result["meta"]["candidates"], 2)
            self.assertEqual(result["meta"]["total"], 1)
        self.ask([LAYER, IDS, PAGE], "--name", "Bell’s Track", code=2)

    def test_broad_candidates(self):
        ids = dict(IDS, objectIds=[20711, *range(1, 101)])
        names = [dict(attributes=dict(OBJECTID=i, Name="Mill Ford", MainTrail=None)) for i in range(1, 100)]
        page = dict(features=[*PAGE["features"], *names, dict(attributes={"OBJECTID": 100})])
        data = self.ask([LAYER, ids, page, PAGE], "--name", "Milford")
        self.assertEqual(data["meta"]["skipped_ids"], [100])
        self.assertEqual(data["meta"]["candidates"], 101)
        self.assertEqual(data["meta"]["total"], 1)
        self.ask([LAYER, ids, dict(page, exceededTransferLimit=True)], "--name", "Milford", code=6)
        self.ask([LAYER, ids], "--bbox", "167,-45,168,-44", code=2)

    def test_literal_fallback(self):
        page = dict(features=[dict(attributes=dict(ATTRS, MainTrail="Garden of Tāne"))])
        names = [dict(attributes=dict(OBJECTID=i, Name="Tane", MainTrail=None)) for i in range(1, 101)]
        for size in (101, 2001):
            replies = [LAYER, dict(IDS, objectIds=[20711, *range(1, size)])]
            if size == 101:
                replies.append(dict(features=[*page["features"], *names]))
            with patch.object(cli, "request", wraps=cli.request) as req:
                data = self.ask([*replies, IDS, page], "--name", "Ta\u0304n", "--bbox", "172,-44,174,-42")
            literal = req.call_args_list[-2].kwargs
            self.assertIn("UPPER(MainTrail) LIKE '%TĀN%'", literal["where"])
            self.assertIn("geometry", literal)
            self.assertEqual(data["meta"]["total"], 1)
            self.assertIn("literal", data["meta"]["warning"])
            self.assertEqual(data["results"][0]["MainTrail"], "Garden of Tāne")
            self.ask([*replies, dict(IDS, objectIds=[])], "--name", "Tan", code=2)
            self.ask([*replies, replies[1]], "--name", "Tan", code=2)

    def test_partial(self):
        legacy = {k: v for k, v in ATTRS.items() if k not in ("ManagedBy", "Description")}
        old = self.ask([LAYER, IDS, dict(features=[dict(attributes=legacy)])], "--name", "Milford")
        self.assertIsNone(old["results"][0]["ManagedBy"])
        self.assertIn("Description", old["meta"]["warning"])
        ids = dict(IDS, objectIds=[5, 20711])
        for bad in [None, dict(attributes=dict(ATTRS, OBJECTID=5, Walk=[]))]:
            page = dict(features=[bad, *PAGE["features"]])
            data = self.ask([LAYER, ids, page], "--name", "Milford")
            self.assertEqual(data["meta"]["skipped_count"], 1)
            self.assertEqual(data["meta"]["skipped_ids"], [5])
            self.assertIn("Skipped 1", data["meta"]["warning"])
            self.assertEqual([r["object_id"] for r in data["results"]], [20711])
        attrs = dict(ATTRS, OBJECTID=5, Walk=777)
        page = dict(GEO, features=[dict(properties=attrs, geometry=None), *GEO["features"]])
        data = self.ask([LAYER, ids, page], "--name", "Milford", "--format", "geojson")
        self.assertEqual(data["meta"]["skipped_ids"], [5])
        self.assertEqual(data["meta"]["unmapped_codes"], [])
        self.assertEqual(len(data["features"]), 1)

    def test_bad_name_in_preselection(self):
        ids = dict(IDS, objectIds=[20711, *range(1, 101)])
        names = [dict(attributes=dict(OBJECTID=i, Name="Mill Ford", MainTrail=None)) for i in range(1, 101)]
        names[0]["attributes"]["Name"] = "Milf�rd"
        page = dict(features=[*PAGE["features"], *names])
        result = self.ask([LAYER, ids, page, PAGE], "--name", "Milford")
        self.assertEqual(result["meta"]["skipped_ids"], [1])

    def test_geo(self):
        args = ["--bbox", "167.92,-44.68,167.93,-44.66", "--format", "geojson"]
        data = self.ask([LAYER, IDS, GEO], *args)
        self.assertEqual(data["features"][0]["geometry"], GEO["features"][0]["geometry"])
        for bad in [dict(GEO, properties={"exceededTransferLimit": True}), dict(GEO, crs={}), dict(GEO, features=[dict(GEO["features"][0], geometry={})])]:
            self.ask([LAYER, IDS, bad], *args, code=6)

    def test_unmapped_and_blank_codes(self):
        edge = dict(features=[dict(attributes=dict(
            ATTRS, Status=" ", MobilityAccess="  ", DogAccess="Dogs prohibited", Walk=10, Bike=999
        ))])
        data = self.ask([LAYER, IDS, edge], "--name", "Milford")
        row = data["results"][0]
        self.assertIsNone(row["Status"])
        self.assertIsNone(row["MobilityAccess"])
        self.assertEqual(row["DogAccess"], "Dogs prohibited")
        self.assertEqual(row["Walk"], "10")
        self.assertEqual(row["Bike"], "999")
        self.assertTrue(data["meta"]["unmapped_codes"])
        self.assertIn("unmapped", data["meta"]["warning"].lower())

        out = io.StringIO()
        with patch.object(cli, "lookup", return_value=data), redirect_stdout(out):
            self.assertEqual(cli.main(["--name", "Milford"]), 0)
        self.assertIn(data["meta"]["warning"], out.getvalue())
        self.assertIn("Walk=10", data["meta"]["warning"])

    def test_integrity(self):
        for page in [dict(features=[]), dict(PAGE, exceededTransferLimit=True),
                     dict(features=[dict(attributes=dict(ATTRS, OBJECTID=2))]),
                     dict(features=[dict(attributes=dict(ATTRS, Bike={"bad": 1}))])]:
            self.ask([LAYER, IDS, page], "--name", "Milford", code=6)
        old = dict(LAYER, editingInfo={"dataLastEditDate": 1})
        self.assertIn("65 days", self.ask([old, IDS, PAGE], "--name", "Milford")["meta"]["warning"])
        for layer in [dict(LAYER, fields=[]),
                      dict(LAYER, serviceItemId="unknown")]:
            self.ask([layer], "--name", "Milford", code=6)
        for bad in ({}, dict(IDS, objectIds=[], features=[{}]), dict(IDS, objectIds=[], count=1), dict(IDS, objectIds=None)):
            self.ask([LAYER, bad], "--name", "absent", code=6)
        self.ask([LAYER, dict(IDS, objectIds=[2, 2])], "--name", "Milford", code=6)

    def test_failures(self):
        self.ask([LAYER, {"error": {"code": 503}}], "--name", "Milford", code=5)
        for term in ["", " ", "wild%", "wild_card", "walk*", "abc;def", "a_b", "a"]:
            self.ask([], "--name", term, code=2)
        self.ask([cli.nzfetch.Blocked("wall")], "--name", "Milford", code=4)
        self.ask([cli.nzfetch.FetchError("down")], "--name", "Milford", code=5)
        err = self.ask([cli.nzfetch.RateLimited("429", retry_after="30")], "--name", "Milford", code=4)
        self.assertEqual(err["error"]["retry_after"], "30")


def passed():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output).run(suite)
    if not result.wasSuccessful():
        print(output.getvalue())
    return result.wasSuccessful() and result.testsRun > 0


def check_redirects():
    empty = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    for change in ("same", "canonical", "drop", "duplicate", "host", "other"):
        replies = iter([LAYER, empty])

        def send(url, **options):
            path, query = url.split("?", 1)
            if path.endswith("/query"):
                fields = query.split("&")
                if change == "drop":
                    fields = [p for p in fields if not p.startswith("where=")]
                elif change == "duplicate":
                    fields.append("where=")
                elif change == "host":
                    path = path.replace("services2.arcgis.com", "example.invalid")
                elif change == "other":
                    path += "/other"
                query = "&".join(reversed(fields)).replace("+", "%20")
            final = url if change == "same" or not path.endswith(("/query", "/other")) else path + "?" + query
            if change == "canonical" and path.endswith("/query"):
                final = path + "/?" + query
            return json.dumps(next(replies)).encode(), "application/json", final

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=send), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--name", "ZZZZNO1234567", "--json"]) == (0 if change in ("same", "canonical") else 6), out.getvalue()


def check_empty():
    replies = [LAYER, json.loads((ROOT / "tests/fixtures/empty.json").read_text())]
    for flags in ([], ["--json"]):
        with patch.object(cli, "fetch_json", side_effect=replies), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--name", "absent", *flags]) == 0, out.getvalue()
        assert "None listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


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
