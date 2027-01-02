#!/usr/bin/env python3
"""Offline checks of the marks and areas lookups against the published records."""
import copy
import json
import sys

import cli
import testkit
from testkit import FakeServer, SkillCase

SAMPLE = testkit.fixture()


def covers(row, query):
    """Stand in for the server's place test: only object 8 is at 176.36,-38.04."""
    return "geometry" not in query or (query["geometry"] == "176.36,-38.04" and row["attributes"]["OBJECTID"] == 8)


def server(sample=SAMPLE, **kw):
    sample = copy.deepcopy(sample)
    return FakeServer({"Accela/FeatureServer/0": sample["marks"], "CraftAreas/FeatureServer/0": sample["areas"]}, keep=covers, **kw)


class Checks(SkillCase):
    def test_nearest_first(self):
        data = self.ask(cli.main, server(), "marks", "--lat", "-38.03", "--lon", "176.40")
        first = data["results"][0]
        self.assertEqual((first["object_id"], first["mark_type"], first["structure"], first["distance_km"]),
                         (361, "Ski Lane Beacon - BOB", "Pole", 0.167))
        self.assertEqual((first["latitude_published"], first["longitude_published"]), ("38 01.817", "176 24.112"))
        far = [r["distance_km"] for r in data["results"]]
        self.assertEqual(far, sorted(far))
        self.assertLessEqual(far[-1], 1)
        self.assertEqual(data["meta"]["latest_data"], "2026-12-27T03:43+13:00")

    def test_published_words_are_unchanged(self):
        source = {r["attributes"]["OBJECTID"]: r["attributes"] for r in SAMPLE["marks"]["features"]}
        for r in self.ask(cli.main, server(page=3), "marks")["results"]:
            a = source.pop(r["object_id"])
            self.assertEqual((r["mark_id"], r["mark_type"], r["description"]),
                             (a["NavigationalAidID"], a["Icon"], a["NavigationalAidDescription"]))
        self.assertEqual(source, {})

    def test_repeated_ids_and_missing_values_are_kept(self):
        same = self.ask(cli.main, server(), "marks", "--text", "DW CB")["results"]
        self.assertGreater(len({r["object_id"] for r in same}), 1)
        blank = [r for r in self.ask(cli.main, server(), "marks")["results"] if r["mark_type"] is None]
        self.assertEqual(len(blank), 1)
        self.assertIn("Buoy", self.plain(cli.main, server(), "marks"))

    def test_mark_filters(self):
        kinds = {r["mark_type"] for r in self.ask(cli.main, server(), "marks", "--type", "ski lane")["results"]}
        self.assertTrue(kinds and all("Ski Lane" in k for k in kinds))
        self.assertIn("Ski Lane Beacon - BOB", self.ask(cli.main, server(), "marks", "--type", "rocket", code=2)["error"]["message"])
        box = self.ask(cli.main, server(), "marks", "--bbox", "176.401,-38.031,176.405,-38.0285")["results"]
        self.assertEqual({r["object_id"] for r in box}, {361, 362})
        none = self.ask(cli.main, server(), "marks", "--text", "zzz")
        self.assertEqual((none["results"], none["meta"]["partial"]), ([], False))
        self.assertIn("Try the bay", none["meta"]["notes"][0])

    def test_areas_by_name_and_type(self):
        for wanted in ("Lake Tarawera", "tarawera"):
            ids = {r["object_id"] for r in self.ask(cli.main, server(), "areas", "--location", wanted)["results"]}
            self.assertEqual(ids, {15, 16, 44, 45})
        for wanted in ("jet ski", "personal water craft"):
            self.assertEqual([r["object_id"] for r in self.ask(cli.main, server(), "areas", "--type", wanted)["results"]], [44])
        lanes = self.ask(cli.main, server(), "areas", "--type", "access lane", "--location", "rotoiti")["results"]
        self.assertEqual({r["object_id"] for r in lanes}, {8, 9})
        self.assertEqual(self.ask(cli.main, server(), "areas", "--type", "jet ski", "--location", "rotoiti")["results"], [])
        self.assertIn("Lake Rotoiti", self.ask(cli.main, server(), "areas", "--location", "Taupo", code=2)["error"]["message"])
        self.ask(cli.main, server(), "areas", "--type", "kayak", code=2)

    def test_areas_at_a_place(self):
        fake = server()
        here = self.ask(cli.main, fake, "areas", "--lat", "-38.04", "--lon", "176.36")
        self.assertEqual([(r["area_type"], r["location"]) for r in here["results"]], [("Water Ski Access Lane", "Tumoana Point, Lake Rotoiti")])
        self.assertFalse(any("distance" in q for _, q in fake.asked))
        fake = server()
        self.ask(cli.main, fake, "areas", "--lat", "-38.04", "--lon", "176.36", "--radius-km", "2")
        self.assertTrue(any(q.get("distance") == "2000.0" for _, q in fake.asked))
        away = self.ask(cli.main, server(), "areas", "--lat", "-40", "--lon", "176.36")
        self.assertEqual((away["results"], away["meta"]["partial"]), ([], False))
        self.assertIn("does not mean there are no rules", away["meta"]["notes"][0])

    def test_geojson(self):
        with_shapes = {s["id"]: s["geometry"] for s in SAMPLE["areas"]["shapes"]}
        for f in self.geojson("areas", "--location", "tikitapu"):
            self.assertEqual(f["geometry"], with_shapes[f["properties"]["object_id"]])
        mark = self.geojson("marks", "--text", "HC 55")[0]
        self.assertEqual(mark["geometry"]["type"], "Point")

    def geojson(self, *argv):
        found = json.loads(self.plain(cli.main, server(), *argv, "--format", "geojson"))["features"]
        self.assertTrue(found)
        return found

    def test_bad_input(self):
        for argv in (["--lat", "-38"], ["--radius-km", "2"], ["--lat", "176", "--lon", "-38"], ["--bbox", "2,2,1,1"], ["--limit", "0"],
                     ["--lat", "-38", "--lon", "176", "--bbox", "176,-39,177,-38"], ["--type", ""], ["--offset", "99"]):
            for command in ("marks", "areas"):
                self.ask(cli.main, server(), command, *argv, code=2)
        self.ask(cli.main, server(), "areas", "--location", "lake", code=2)

    def test_odd_or_changed_source(self):
        sample = copy.deepcopy(SAMPLE)
        sample["marks"]["features"][0]["geometry"] = None
        sample["areas"]["features"][0]["attributes"]["Location"] = " "
        for command, name in (("marks", "marks"), ("areas", "areas")):
            data = self.ask(cli.main, server(sample), command)
            self.assertEqual((data["meta"]["skipped_count"], data["meta"]["partial"]), (1, True))
            self.assertEqual(len(data["results"]), len(SAMPLE[name]["features"]) - 1)
        sample["marks"]["layer"]["fields"].pop()
        sample["areas"]["features"] = []
        self.ask(cli.main, server(sample), "marks", code=6)
        self.ask(cli.main, server(sample), "areas", code=6)

    def test_outages(self):
        self.outages(cli.main, "marks")
        self.outages(cli.main, "areas")


if __name__ == "__main__":
    raise SystemExit(testkit.contract(sys.modules[__name__]))
