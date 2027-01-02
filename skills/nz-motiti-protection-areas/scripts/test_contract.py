#!/usr/bin/env python3
"""Offline checks of the Motiti lookup against the published records."""
import contextlib
import copy
import io
import json
import sys
from unittest.mock import patch

import cli
import testkit
from testkit import FakeServer, SkillCase

SAMPLE = testkit.fixture()


def covers(row, query):
    """Stand in for the server's point test: 176.42,-37.54 is in area 1 and nothing else is covered."""
    if "geometry" not in query:
        return True
    return query["geometry"] == "176.42,-37.54" and row["attributes"].get("ProtectionAreaID") == "MPA1"


def server(sample=SAMPLE, **kw):
    sample = copy.deepcopy(sample)
    return FakeServer({"/128": sample["areas"], "/129": sample["points"]}, keep=covers, **kw)


class Checks(SkillCase):
    def test_all_areas_with_points_in_order(self):
        data = self.ask(cli.main, server())
        self.assertEqual([k["area_id"] for k in data["results"]], ["MPA1", "MPA2", "MPA3"])
        for k in data["results"]:
            self.assertEqual([p["point"] for p in k["reference_points"]], ["1", "2", "3", "4", "5", "6"])
        first = data["results"][0]["reference_points"][0]
        self.assertEqual((first["latitude_ddm"], first["longitude_ddm"]), ("-37\u00b0 31.45237833'", "+176\u00b0 24.98953300'"))
        self.assertEqual((first["latitude_dd"], first["x_nztm"]), (-37.52420631, 1901933))
        self.assertEqual(data["meta"]["latest_data"], "2026-04-22T14:19+12:00")
        self.assertIn("Operative 11 Aug 2021", data["meta"]["plan_layer"])

    def test_names(self):
        for wanted, area in (("astrolabe", "MPA1"), ("\u014ctaiti", "MPA1"), ("Te Papa", "MPA1"), ("schooner rocks", "MPA2"),
                             ("Motuhaku", "MPA2"), ("plate", "MPA3"), ("mpa3", "MPA3")):
            self.assertEqual([k["area_id"] for k in self.ask(cli.main, server(), "--area", wanted)["results"]], [area])
        self.assertEqual(len(self.ask(cli.main, server(), "--area", "Motiti")["results"]), 3)
        self.assertIn("MPA2 Schooner Rocks", self.ask(cli.main, server(), "--area", "kermadec", code=2)["error"]["message"])

    def test_place(self):
        inside = self.ask(cli.main, server(), "--lat", "-37.54", "--lon", "176.42")
        self.assertEqual([k["area_id"] for k in inside["results"]], ["MPA1"])
        outside = self.ask(cli.main, server(), "--lat", "-37", "--lon", "176.42")
        self.assertEqual((outside["results"], outside["meta"]["partial"]), ([], False))
        self.assertIn("Other closures", outside["meta"]["notes"][0])
        self.assertIn("No matching records", self.plain(cli.main, server(), "--lat", "-37", "--lon", "176.42"))

    def test_bad_input(self):
        for argv in (["--lat", "-37"], ["--lon", "176"], ["--lat", "176", "--lon", "-37"], ["--area", ""], ["--bbox", "1,1,0,0"],
                     ["--lat", "-37", "--lon", "176", "--bbox", "176,-38,177,-37"], ["--nope"]):
            self.ask(cli.main, server(), *argv, code=2)

    def test_boundaries_keep_published_shape(self):
        out = io.StringIO()
        with patch.object(cli.arcgis.nzfetch, "fetch_json", side_effect=server()), contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["--area", "MPA2", "--format", "geojson"]), 0)
        feature = json.loads(out.getvalue())["features"][0]
        wanted = next(s for s in SAMPLE["areas"]["shapes"] if s["id"] == feature["properties"]["object_id"])
        self.assertEqual(feature["geometry"], wanted["geometry"])

    def test_missing_or_bad_points_are_partial(self):
        sample = copy.deepcopy(SAMPLE)
        sample["points"]["features"][0]["attributes"]["Lat_DDM"] = None
        data = self.ask(cli.main, server(sample))
        self.assertEqual((data["meta"]["partial"], data["meta"]["skipped_count"], len(data["results"])), (True, 1, 3))
        sample["points"]["features"] = [r for r in SAMPLE["points"]["features"] if r["attributes"]["ProtectionAreaID"] != "MPA3"]
        data = self.ask(cli.main, server(sample), "--area", "plate")
        self.assertTrue(data["meta"]["partial"])
        self.assertIn("MPA3", data["meta"]["notes"][0])

    def test_changed_or_empty_source(self):
        sample = copy.deepcopy(SAMPLE)
        sample["areas"]["features"] = []
        self.ask(cli.main, server(sample), code=6)
        sample = copy.deepcopy(SAMPLE)
        sample["points"]["layer"]["fields"].pop()
        self.ask(cli.main, server(sample), code=6)

    def test_outages(self):
        self.outages(cli.main)


if __name__ == "__main__":
    raise SystemExit(testkit.contract(sys.modules[__name__]))
