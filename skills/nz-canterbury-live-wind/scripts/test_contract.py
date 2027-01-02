#!/usr/bin/env python3
"""Offline checks of the wind lookup against one real set of readings."""
import copy
from datetime import datetime, timedelta, timezone
import sys
from unittest.mock import patch

import cli
import testkit
from testkit import FakeServer, SkillCase

SAMPLE = testkit.fixture()
TAKEN = datetime(2026, 12, 30, 7, 38, tzinfo=timezone.utc)


def server(sample=SAMPLE, **kw):
    return FakeServer({"/MapServer/0": copy.deepcopy(sample)}, **kw)


def changed(station, **values):
    sample = copy.deepcopy(SAMPLE)
    next(r for r in sample["features"] if r["attributes"]["station"] == station)["attributes"].update(values)
    return sample


class Checks(SkillCase):
    def setUp(self):
        self.at(TAKEN)

    def at(self, when):
        clock = patch.object(cli, "now", return_value=when)
        clock.start()
        self.addCleanup(clock.stop)

    def test_current_stations_only(self):
        data = self.ask(cli.main, server())
        self.assertEqual([r["station"] for r in data["results"]], ["Geraldine", "Kaiapoi", "Rangiora", "Woolston"])
        self.assertTrue(all(r["current"] and r["minutes_old"] == 8 for r in data["results"]))
        r = data["results"][1]
        self.assertEqual((r["wind_speed_kmh"], r["direction"], r["direction_degrees"], r["measured_at"]),
                         (13, "SE", 115, "2026-12-30T20:30+13:00"))
        note = data["meta"]["notes"][0]
        for silent in ("Ashburton (last 2025-11-05)", "StAlbans (last 2020-11-18)", "Washdyke (last 2019-04-15)"):
            self.assertIn(silent, note)
        self.assertFalse(data["meta"]["partial"])

    def test_silent_station_is_marked(self):
        data = self.ask(cli.main, server(), "--station", "ashburton")
        self.assertFalse(data["results"][0]["current"])
        self.assertTrue(data["meta"]["notes"][0].startswith("NOT CURRENT: Ashburton last reported on 2025-11-05"))
        self.assertTrue(self.plain(cli.main, server(), "--station", "ashburton").startswith("NOT CURRENT"))

    def test_missing_direction(self):
        for wanted in ("St Albans", "stalbans"):
            r = self.ask(cli.main, server(), "--station", wanted)["results"][0]
            self.assertEqual((r["direction"], r["direction_degrees"]), (None, None))
        self.assertIn("direction not recorded", self.plain(cli.main, server(), "--station", "St Albans"))
        north = self.ask(cli.main, server(changed("Kaiapoi", winddirection=0.0, windcardinal="N")), "--station", "Kaiapoi")["results"][0]
        self.assertEqual((north["direction"], north["direction_degrees"]), ("N", 0))

    def test_nearest(self):
        near = self.ask(cli.main, server(), "--lat", "-43.38", "--lon", "172.65", "--radius-km", "15")
        self.assertEqual([r["station"] for r in near["results"]], ["Kaiapoi", "Rangiora"])
        town = self.ask(cli.main, server(), "--lat", "-43.9", "--lon", "171.75")
        self.assertEqual([r["station"] for r in town["results"]], ["Geraldine"])
        self.assertTrue(town["meta"]["notes"][0].startswith("Ashburton is closer (1.5 km)"))
        far = self.ask(cli.main, server(), "--lat", "-36.85", "--lon", "174.76")
        self.assertEqual((far["results"], far["meta"]["partial"]), ([], False))
        self.assertIn("The nearest is Rangiora", far["meta"]["notes"][0])

    def test_nothing_current_is_an_error(self):
        self.at(TAKEN + timedelta(hours=2))
        failed = self.ask(cli.main, server(), code=5)
        self.assertIn("2026-12-30T20:30+13:00", failed["error"]["message"])
        self.ask(cli.main, server(), "--lat", "-43.38", "--lon", "172.65", code=5)
        self.assertFalse(self.ask(cli.main, server(), "--station", "Kaiapoi")["results"][0]["current"])

    def test_unusable_readings(self):
        for bad in ({"windspeed_kph": None}, {"windspeed_kph": -9999}, {"date_time": None}, {"date_time": 1798900000000}):
            data = self.ask(cli.main, server(changed("Kaiapoi", **bad)))
            self.assertEqual((len(data["results"]), data["meta"]["partial"], data["meta"]["skipped"][0]["record"]), (3, True, "Kaiapoi"))
            self.assertIn("Kaiapoi", self.ask(cli.main, server(changed("Kaiapoi", **bad)), "--station", "Kaiapoi", code=6)["error"]["message"])
        calm = self.ask(cli.main, server(changed("Kaiapoi", windspeed_kph=0)), "--station", "Kaiapoi")["results"][0]
        self.assertEqual(calm["wind_speed_kmh"], 0)

    def test_bad_input_and_changed_source(self):
        self.assertIn("Rangiora", self.ask(cli.main, server(), "--station", "Akaroa", code=2)["error"]["message"])
        for argv in (["--lat", "-43"], ["--radius-km", "5"], ["--station", "Kaiapoi", "--lat", "-43", "--lon", "172"], ["--station", ""]):
            self.ask(cli.main, server(), *argv, code=2)
        sample = copy.deepcopy(SAMPLE)
        sample["layer"]["fields"].pop()
        self.ask(cli.main, server(sample), code=6)
        sample = copy.deepcopy(SAMPLE)
        sample["features"] = []
        self.ask(cli.main, server(sample), code=6)

    def test_future_and_exact_freshness_boundary(self):
        for minutes, current in ((60, True), (61, False)):
            ms = (TAKEN - timedelta(minutes=minutes)).timestamp() * 1000
            data = self.ask(cli.main, server(changed("Kaiapoi", date_time=ms)), "--station", "Kaiapoi")
            self.assertEqual(data["results"][0]["current"], current)
        future = (TAKEN + timedelta(minutes=10)).timestamp() * 1000
        self.ask(cli.main, server(changed("Kaiapoi", date_time=future)), "--station", "Kaiapoi", code=6)

    def test_unmapped_station_and_radius(self):
        args = ("--lat", "-43.3844", "--lon", "172.65184", "--radius-km", "0.01")
        self.assertEqual(self.ask(cli.main, server(page=2), *args)["results"], [])
        sample = copy.deepcopy(SAMPLE)
        sample["features"][0]["geometry"] = None
        data = self.ask(cli.main, server(sample), *args)
        self.assertTrue(data["meta"]["partial"])
        self.assertEqual(data["meta"]["skipped"][0]["record"], "Woolston")

    def test_outages(self):
        self.outages(cli.main)


if __name__ == "__main__":
    raise SystemExit(testkit.contract(sys.modules[__name__]))
