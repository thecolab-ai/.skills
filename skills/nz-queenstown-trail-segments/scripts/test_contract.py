#!/usr/bin/env python3
"""Offline checks of the trail section lookup against trimmed real records."""
import copy
import sys

import cli
import testkit
from testkit import FakeServer, SkillCase

SAMPLE = testkit.fixture()
PATH = "/FeatureServer/26"


def server(**kw):
    return FakeServer({PATH: copy.deepcopy(SAMPLE)}, **kw)


class Checks(SkillCase):
    def test_named_trail(self):
        fake = server(page=3)
        data = self.ask(cli.main, fake, "segments", "--trail", "kawarau gorge")
        self.assertEqual([r["object_id"] for r in data["results"]], [162, 361, 757, 958])
        first = data["results"][0]
        self.assertEqual((first["average_width_m"], first["length_m"], first["surface"]), (1.2, 2673.34, "Metalled"))
        self.assertEqual(first["cycle_grade"], "Grade 3 - Intermediate - Cycle Trail")
        self.assertEqual(data["meta"]["latest_data"], "2026-12-30T00:04+13:00")
        self.assertEqual([q["resultOffset"] for p, q in fake.asked if "resultOffset" in q], ["0", "3", "6", "9"])
        self.assertTrue(all(q["where"] == "ASSTAT='02'" for p, q in fake.asked if "where" in q))
        self.assertFalse(data["meta"]["partial"])

    def test_odd_values_are_flagged_not_repeated(self):
        rows = {r["object_id"]: r for r in self.ask(cli.main, server(), "segments")["results"]}
        self.assertIsNone(rows[1369]["average_width_m"])
        self.assertIn("2000 m", rows[1369]["flags"][0])
        self.assertIsNone(rows[788]["average_width_m"])
        for placeholder in (310, 1450):
            self.assertIsNone(rows[placeholder]["trail_name"])
            self.assertTrue(rows[placeholder]["flags"])
        self.assertEqual(rows[310]["track_type"], "Other")

    def test_filters(self):
        def ids(*argv):
            return [r["object_id"] for r in self.ask(cli.main, server(), "segments", *argv)["results"]]
        self.assertEqual(ids("--grade", "walking"), [161, 1369])
        self.assertEqual(ids("--grade", "5"), [511])
        self.assertEqual(ids("--surface", "natural", "--locality", "ben lomond"), [511])
        fake = server()
        self.ask(cli.main, fake, "segments", "--lat", "-44.97", "--lon", "168.77", "--radius-km", "0.5")
        self.assertEqual((fake.asked[1][1]["geometry"], fake.asked[1][1]["distance"]), ("168.77,-44.97", "500.0"))

    def test_nothing_found_is_an_answer(self):
        data = self.ask(cli.main, server(), "segments", "--trail", "no such trail")
        self.assertEqual((data["results"], data["meta"]["matched"]), ([], 0))
        self.assertIn("No section", data["meta"]["notes"][0])
        empty = FakeServer({PATH: {**SAMPLE, "features": []}})
        self.assertEqual(self.ask(cli.main, empty, "segments", "--bbox=168,-45,168.1,-44.9")["results"], [])
        self.assertIn("No matching records", self.plain(cli.main, server(), "segments", "--trail", "zzz"))

    def test_bad_input(self):
        for argv in (["--grade", "9"], ["--surface", "lava"], ["--lat", "-45"], ["--radius-km", "2"], ["--limit", "0"],
                     ["--trail", "??"], ["--trail", ""], ["--lat", "168", "--lon", "-45"], ["--bbox", "1,2,3"],
                     ["--offset", "500"], ["--lat", "-45", "--lon", "168", "--bbox", "168,-45,169,-44"]):
            self.ask(cli.main, server(), "segments", *argv, code=2)

    def test_one_bad_record_does_not_hide_the_rest(self):
        broken = copy.deepcopy(SAMPLE)
        broken["features"][0]["attributes"]["EditDate"] = "yesterday"
        data = self.ask(cli.main, FakeServer({PATH: broken}), "segments")
        self.assertEqual((len(data["results"]), data["meta"]["skipped_count"]), (len(SAMPLE["features"]) - 1, 1))
        self.assertTrue(data["meta"]["partial"])
        self.assertIn("objectid", data["meta"]["skipped"][0]["record"])

    def test_short_or_changed_source(self):
        self.assertTrue(self.ask(cli.main, server(count=50), "segments")["meta"]["partial"])
        self.ask(cli.main, FakeServer({PATH: {**SAMPLE, "features": []}}, count=5), "segments", code=6)
        changed = copy.deepcopy(SAMPLE)
        changed["layer"]["fields"] = [f for f in changed["layer"]["fields"] if f["name"] != "AVWIDTHM"]
        self.assertIn("AVWIDTHM", self.ask(cli.main, FakeServer({PATH: changed}), "segments", code=6)["error"]["message"])

    def test_trails_parts_and_geojson(self):
        data = self.ask(cli.main, server(), "trails", "--trail", "gorge")
        self.assertEqual(data["results"], [{"trail_name": "Kawarau Gorge Trail", "sections": 4, "localities": ["Gibbston"]}])
        part = self.ask(cli.main, server(), "segments", "--limit", "2", "--offset", "1")
        self.assertEqual((len(part["results"]), part["meta"]["matched"]), (2, len(SAMPLE["features"])))
        self.assertIn("records 2 to 3", part["meta"]["notes"][0])

    def test_shapes(self):
        import contextlib
        import io
        import json
        from unittest.mock import patch
        out = io.StringIO()
        with patch.object(cli.arcgis.nzfetch, "fetch_json", side_effect=server()), contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["segments", "--trail", "wharehuanui", "--format", "geojson"]), 0)
        shape = json.loads(out.getvalue())
        self.assertEqual(shape["type"], "FeatureCollection")
        self.assertEqual(shape["features"][0]["geometry"]["type"], "LineString")
        self.assertEqual(shape["features"][0]["properties"]["object_id"], 154)

    def test_outages(self):
        self.outages(cli.main, "segments")


if __name__ == "__main__":
    raise SystemExit(testkit.contract(sys.modules[__name__]))
