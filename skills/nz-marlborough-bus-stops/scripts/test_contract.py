#!/usr/bin/env python3
"""Offline checks of the bus stop lookup against real records."""
import copy
import json
import sys

import cli
import testkit
from testkit import FakeServer, SkillCase

SAMPLE = testkit.fixture()


def server(sample=SAMPLE, **kw):
    sample = copy.deepcopy(sample)
    return FakeServer({"Bus_Stops/FeatureServer/5": sample["stops"], "Bus_Routes/FeatureServer/4": sample["lines"]}, **kw)


def names(data):
    return [r["stop"] for r in data["results"]]


class Checks(SkillCase):
    def test_town(self):
        data = self.ask(cli.main, server(), "stops", "--town", "picton")
        self.assertEqual(names(data), ["Queen Charlotte College", "Wellington St", "Nelson Square", "Picton i-SITE"])
        self.assertEqual(data["results"][3], {"object_id": 44, "stop": "Picton i-SITE", "town": "Picton", "routes": ["Picton-Blenheim"],
                                              "stop_number": 4, "latitude": -41.288193, "longitude": 174.005155})
        self.assertTrue(any("Blenheim Library" in n for n in data["meta"]["notes"]))
        self.assertIn("Spring Creek", self.ask(cli.main, server(), "stops", "--town", "Renwick", code=2)["error"]["message"])

    def test_routes_and_shared_stops(self):
        picton = self.ask(cli.main, server(), "stops", "--route", "picton")
        self.assertEqual(names(picton)[:3], ["Countdown, Seymour St", "Waikawa Bay", "Queen Charlotte College"])
        for wanted in ("3", "Picton-Blenheim", "Picton to Blenheim"):
            self.assertEqual(names(self.ask(cli.main, server(), "stops", "--route", wanted)), names(picton))
        north = names(self.ask(cli.main, server(), "stops", "--route", "Blenheim North"))
        self.assertIn("Railway Station", north)
        self.assertEqual(north[-1], "Blenheim Library")
        for wanted in ("Blenheim", "4", "east"):
            self.assertIn("Picton-Blenheim", self.ask(cli.main, server(), "stops", "--route", wanted, code=2)["error"]["message"])

    def test_placeholder_town_and_missing_number(self):
        r = self.ask(cli.main, server(), "stops", "--name", "library")["results"][0]
        self.assertEqual((r["town"], r["stop_number"], r["routes"]), (None, None, ["North", "South"]))
        self.assertIn("town not recorded", self.plain(cli.main, server(), "stops", "--name", "library"))

    def test_radius_before_rounding(self):
        data = self.ask(cli.main, server(), "stops", "--lat", "-41.288197", "--lon", "174.005155", "--radius-km", "0.0003")
        self.assertEqual(data["results"], [])

    def test_nearest(self):
        near = self.ask(cli.main, server(), "stops", "--lat", "-41.2885", "--lon", "174.0070", "--radius-km", "0.5")
        self.assertEqual(names(near), ["Wellington St", "Picton i-SITE"])
        self.assertLess(near["results"][0]["distance_km"], near["results"][1]["distance_km"])
        far = self.ask(cli.main, server(), "stops", "--lat", "-41.4", "--lon", "174.0")
        self.assertEqual((far["results"], far["meta"]["partial"]), ([], False))
        self.assertTrue(any("The nearest is Spring Creek" in n for n in far["meta"]["notes"]))

    def test_every_answer_says_there_are_no_times(self):
        for argv in (["stops"], ["stops", "--name", "zzz"], ["routes"]):
            self.assertIn("No departure times", self.ask(cli.main, server(page=4), *argv)["meta"]["notes"][-1])

    def test_lines(self):
        data = self.ask(cli.main, server(), "routes", "--route", "3")
        self.assertEqual((len(data["results"]), {r["route"] for r in data["results"]}), (5, {"Picton"}))
        shown = json.loads(self.plain(cli.main, server(), "routes", "--route", "south", "--format", "geojson"))
        self.assertIn(shown["features"][0]["geometry"]["type"], ("LineString", "MultiLineString"))
        points = json.loads(self.plain(cli.main, server(), "stops", "--town", "waikawa", "--format", "geojson"))
        self.assertEqual(points["features"][0]["geometry"]["coordinates"], [174.047683, -41.266756])

    def test_bad_input(self):
        for argv in (["--lat", "-41"], ["--radius-km", "1"], ["--limit", "0"], ["--name", "!"], ["--offset", "99"],
                     ["--lat", "-41", "--lon", "174", "--bbox", "173,-42,175,-41"]):
            self.ask(cli.main, server(), "stops", *argv, code=2)

    def test_odd_or_changed_source(self):
        sample = copy.deepcopy(SAMPLE)
        sample["stops"]["features"][0]["geometry"] = None
        sample["stops"]["features"][1]["attributes"]["RouteName"] = None
        data = self.ask(cli.main, server(sample), "stops", "--route", "north")
        self.assertEqual((data["meta"]["skipped"][0]["record"], data["meta"]["partial"]), ("Countdown, Seymour St", True))
        self.assertTrue(any("No route is recorded for: Seymour Square" in n for n in data["meta"]["notes"]))
        sample["stops"]["layer"]["fields"].pop()
        self.ask(cli.main, server(sample), "stops", code=6)
        sample["lines"]["features"] = []
        self.ask(cli.main, server(sample), "routes", code=6)

    def test_outages(self):
        self.outages(cli.main, "stops")
        self.outages(cli.main, "routes")


if __name__ == "__main__":
    raise SystemExit(testkit.contract(sys.modules[__name__]))
