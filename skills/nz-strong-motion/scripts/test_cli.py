"""Offline tests on trimmed real replies from 30 December 2026."""
import contextlib
import copy
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
STRONG, QUAKE, RECENT = (json.loads((FIXTURES / f"{n}.json").read_text(encoding="utf-8")) for n in ("strong", "quake", "recent"))
EVENT = ["event", "2020p666015"]


def ask(*argv, strong=STRONG, quake=QUAKE, recent=RECENT, error=None):
    def fetch(url, **_kw):
        if error and error[0] in url:
            raise error[1]
        data = strong if "/strong/" in url else recent if "MMI=3" in url else quake
        body = b"" if data is None else data.encode() if isinstance(data, str) else json.dumps(data).encode()
        return body, "application/json", url

    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", fetch), contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    return code, json.loads(out.getvalue())


def changed(**props):
    data = copy.deepcopy(STRONG)
    data["features"][0]["properties"].update(props)
    return data


class Event(unittest.TestCase):
    def test_bad_geometry_and_event_identity(self):
        odd = copy.deepcopy(STRONG)
        odd["features"][0]["geometry"]["coordinates"] = []
        self.assertEqual(ask(*EVENT, strong=odd)[1]["meta"]["skipped_count"], 1)
        other = copy.deepcopy(QUAKE)
        other["features"][0]["properties"]["publicID"] = "2016p858000"
        self.assertEqual(ask(*EVENT, quake=other)[0], 6)
        self.assertEqual(ask(*EVENT, quake={"error": "failed", "features": []})[0], 6)

    def test_values_units_and_order(self):
        code, data = ask(*EVENT)
        top = data["results"][0]
        self.assertEqual((code, top["station"], top["pga_horizontal_percent_g"], top["mmi"]), (0, "BWRS", 1.89870098, 4))
        self.assertEqual(data["meta"]["earthquake"]["time_nz"], "2020-09-03T22:13:00+12:00")
        self.assertIn("percent", data["meta"]["units"]["pga"])

    def test_missing_direction_is_null_and_sorts_last(self):
        _, data = ask(*EVENT)
        self.assertIsNone(data["results"][-1]["pga_horizontal_percent_g"])
        self.assertIsNotNone(data["results"][-1]["pga_vertical_percent_g"])
        self.assertFalse(data["meta"]["partial"])

    def test_filters(self):
        self.assertEqual([r["station"] for r in ask(*EVENT, "--station", "adcs")[1]["results"]], ["ADCS"])
        self.assertEqual({r["station"] for r in ask(*EVENT, "--station", "wellington")[1]["results"]}, {"BOWS"})
        self.assertEqual({r["station"] for r in ask(*EVENT, "--bbox", "174,-42,175,-41")[1]["results"]}, {"BOWS", "ARKS"})
        near = ask(*EVENT, "--sort", "distance", "--limit", "2")[1]
        self.assertEqual(near["results"][0]["station"], "BTWS")
        self.assertTrue(near["meta"]["truncated"])

    def test_no_station_match_is_an_empty_answer(self):
        code, data = ask(*EVENT, "--station", "Timbuktu")
        self.assertEqual((code, data["results"], data["meta"]["matching_stations"]), (0, [], 0))
        self.assertIn("match", data["meta"]["warnings"][0])

    def test_no_product_is_not_no_shaking(self):
        code, data = ask(*EVENT, strong=None)
        self.assertEqual((code, data["results"]), (5, []))
        self.assertIn("does not mean there was no shaking", data["error"]["message"])

    def test_bad_questions(self):
        for argv in (["event", "abc"], ["event", "2020p66601"], [*EVENT, "--bbox", "1,2,3"], [*EVENT, "--limit", "0"], [*EVENT, "--sort", "size"],
                     [*EVENT, "--station", " "], ["recent", "--min-mag", "-1"], ["recent", "--limit", "50"], []):
            self.assertEqual(ask(*argv)[0], 2, argv)
        self.assertEqual(ask(*EVENT, quake={"type": "FeatureCollection", "features": []})[0], 2)

    def test_odd_station_is_skipped(self):
        for bad in (changed(pga_h="x"), changed(pgv_v=-1), changed(name=None)):
            code, data = ask(*EVENT, strong=bad)
            self.assertEqual((code, data["meta"]["skipped_count"], data["meta"]["partial"], len(data["results"])), (0, 1, True, len(STRONG["features"]) - 1))
            self.assertIn("nz_", data["meta"]["skipped"][0])

    def test_changed_source(self):
        self.assertEqual(ask(*EVENT, strong={"data": []})[0], 6)
        self.assertEqual(ask(*EVENT, strong="{oops")[0], 6)
        self.assertEqual(ask("event", "2016p858000")[0], 6)  # the reply is for another earthquake

    def test_withdrawn_and_network(self):
        gone = copy.deepcopy(QUAKE)
        gone["features"][0]["properties"]["quality"] = "deleted"
        self.assertIn("withdrawn", " ".join(ask(*EVENT, quake=gone)[1]["meta"]["warnings"]))
        self.assertEqual(ask(*EVENT, error=("strong", cli.nzfetch.Blocked("403")))[0], 4)
        self.assertEqual(ask(*EVENT, error=("strong", cli.nzfetch.FetchError("down")))[0], 5)

    def test_geojson(self):
        code, data = ask(*EVENT, "--station", "BWRS", "--format", "geojson")
        self.assertEqual((code, data["type"], data["features"][0]["geometry"]["coordinates"]), (0, "FeatureCollection", [173.905118, -41.439544]))


class Recent(unittest.TestCase):
    def test_no_stations_and_wrong_product(self):
        _, data = ask("recent", strong={"features": []})
        self.assertFalse(data["results"][0]["measurements_published"])
        _, data = ask("recent", strong=STRONG)
        self.assertIsNone(data["results"][0]["measurements_published"])
        self.assertTrue(data["meta"]["partial"])
        self.assertEqual(ask("recent", recent={"features": []})[0], 0)

    def test_magnitude_before_rounding(self):
        recent = copy.deepcopy(RECENT)
        for item in recent["features"]:
            item["properties"]["magnitude"] = 3.99
        self.assertFalse(ask("recent", recent=recent)[1]["results"])

    def test_withdrawn_left_out_and_products_checked(self):
        code, data = ask("recent", strong={"features": STRONG["features"]})
        self.assertEqual((code, len(data["results"])), (0, 3))
        self.assertGreater(data["meta"]["withdrawn_left_out"], 0)
        self.assertTrue(all(r["measurements_published"] for r in data["results"]))
        self.assertFalse(any(r["measurements_published"] for r in ask("recent", strong=None)[1]["results"]))

    def test_none_that_big_is_an_empty_answer(self):
        code, data = ask("recent", "--min-mag", "9")
        self.assertEqual((code, data["results"], data["meta"]["partial"]), (0, [], False))

    def test_unchecked_product_is_unknown(self):
        _, data = ask("recent", error=("strong", cli.nzfetch.FetchError("down")))
        self.assertIsNone(data["results"][0]["measurements_published"])
        self.assertTrue(data["meta"]["partial"])

    def test_one_odd_quake(self):
        odd = copy.deepcopy(RECENT)
        odd["features"][-1]["properties"]["time"] = None
        _, data = ask("recent", recent=odd)
        self.assertEqual((len(data["results"]), data["meta"]["skipped_count"]), (2, 1))
        self.assertEqual(ask("recent", recent={"features": [], "error": "failed"})[0], 6)


if __name__ == "__main__":
    unittest.main()
