#!/usr/bin/env python3
"""Offline tests on trimmed real LINZ and Stats NZ records."""
import contextlib
import copy
import io
import json
import sys
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cli  # noqa: E402

FIXTURE = json.loads((ROOT / "tests/fixtures/layers.json").read_text(encoding="utf-8"))
FORBIDDEN = {"owner": "Jane Example", "owners": "Jane Example", "ratepayer_name": "Jane Example", "info_note": "Named after Jane Example"}


class Source:
    """Stands in for the ArcGIS layers; `break_layer` fails one, `extra` pollutes every record."""

    def __init__(self, break_layer=None, extra=None, drop=None, truncated=False):
        self.break_layer, self.extra, self.drop, self.truncated = break_layer, extra or {}, drop, truncated
        self.urls = []

    def __call__(self, url, **_):
        self.urls.append(url)
        if self.break_layer and self.break_layer in url:
            raise cli.nzfetch.FetchError("The read operation timed out")
        if "/query" not in url:
            return {"editingInfo": {"dataLastEditDate": 1796699542210}}
        for spec in cli.BOUNDARY_SETS:
            if url.startswith(spec["url"] + "/"):
                found = FIXTURE["areas"][spec["name"]]
                break
        else:
            found = FIXTURE["places" if "Place_Names" in url else "addresses"]
            if "Place_Names" not in url:
                number = 40 if "address_number%3D40" in url else 13 if "address_number%3D13" in url else 0
                found = [f for f in found if f["attributes"]["address_number"] <= number <= (f["attributes"]["address_number_high"] or f["attributes"]["address_number"])]
        found = copy.deepcopy(found)
        for feature in found:
            feature["attributes"].update(self.extra)
            feature["attributes"].pop(self.drop, None)
        return {"features": found, **({"exceededTransferLimit": True} if self.truncated else {})}


def run(*argv, **source):
    fake, out, err = Source(**source), io.StringIO(), io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", fake), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    text = out.getvalue()
    return code, json.loads(text) if "--json" in argv else text + err.getvalue(), fake


class AddressTests(unittest.TestCase):
    def test_one_match_has_coordinates_and_dated_areas(self):
        code, data, _ = run("address", "40 gillies ave, Epsom, Auckland 1023", "--json")
        self.assertEqual((code, data["match_status"], data["total_matches"]), (0, "one_match", 1))
        row = data["results"][0]
        self.assertEqual((row["lat"], row["lon"], row["areas_status"]), (-36.8716482, 174.7745882, "complete"))
        areas = {(a["type"], a["boundary_year"]): (a["code"], a["name"]) for s in row["boundary_sets"] for a in s["areas"]}
        self.assertEqual(areas["sa2", 2023], ("138501", "Newmarket"))
        self.assertEqual(areas["regional_council", 2025], ("02", "Auckland"))
        self.assertEqual(areas["general_electorate", 2025][1], "Epsom")
        self.assertEqual(areas["maori_electorate", 2025][1], "Tāmaki Makaurau")
        self.assertIn(("meshblock", 2026), areas)
        self.assertEqual(data["meta"]["licence"], "CC BY 4.0")
        self.assertNotIn("status", data)  # scripts/run_skill.py reads that key as a failure
        self.assertTrue(data["meta"]["latest_data"].startswith("2026-12-08"))

    def test_a_postcode_is_ignored_wherever_it_is_written(self):
        for text in ("40 Gillies Avenue, 1023 Epsom", "40 Gillies Avenue 1023, Epsom, Auckland", "40 Gillies Ave, Epsom 1023 Auckland", "40 Gillies Ave, Epsom, 1023, NZ",
                     "40 Gillies Avenue, Epsom 1023.", "40 Gillies Avenue, Epsom (1023)", "40 Gillies Avenue, Epsom 1023!", "40 Gillies Avenue, Epsom [1023]",
                     "40 Gillies Avenue, Epsom - 1023", "40 Gillies Avenue, Epsom-1023", "40 Gillies Avenue, Epsom \"1023\"",
                     "40 Gillies Avenue, Epsom /1023", "40 Gillies Avenue, Epsom/1023", "40 Gillies Avenue/1023 Epsom", "40 Gillies Avenue, Epsom, New Zealand 1023",
                     "40 Gillies Avenue, Epsom, 1023, New Zealand.", "40 Gillies Avenue, Epsom, NZ 1023", "40 Gillies Avenue, Epsom, N.Z. 1023.", "40 Gillies Avenue, Epsom/1023, N. Z.", "40 Gillies Avenue, Epsom, N. Z. 1023", "40 Gillies Avenue, Epsom 1023 N Z", "40 Gillies Avenue, Epsom 1023 (New Zealand)",
                     "40 Gillies Avenue, Epsom, Auckland, Aotearoa New Zealand 1023", "40 Gillies Avenue, Epsom, Auckland-1023-NZ", "40 Gillies Avenue, 1023, Epsom, New  Zealand"):
            _, data, _ = run("address", text, "--no-areas", "--json")
            self.assertEqual([r["full_address"] for r in data["results"]], ["40 Gillies Avenue, Epsom, Auckland"], text)
            self.assertIn("Ignored postcode 1023", " ".join(data["notes"]))
        for text in ("40 Gillies Avenue, Epsom, New Zealand", "40 Gillies Avenue, Epsom, NZ.", "40 Gillies Avenue Epsom Aotearoa"):
            self.assertEqual(cli.parse_address(text)["tokens"], cli.tokens("Gillies Avenue Epsom"), text)
        for text, words in (("12 New Zealand Drive, Epsom", ["new", "zealand", *cli.tokens("Drive Epsom")]), ("12 Aotearoa Road", cli.tokens("Aotearoa Road")), ("5 State Highway 1, 0110 Whangarei", ["sh", "1", "whangarei"]), ("5 State Hwy 1000", ["sh", "1000"]), ("5 SH 1000, 0110", ["sh", "1000"]),
                            ("56 Albany Highway, 0632 Greenhithe", ["albany", *cli.tokens("Highway Greenhithe")])):
            self.assertEqual(cli.parse_address(text)["tokens"], words, text)

    def test_ambiguous_address_lists_all_and_looks_up_no_areas(self):
        code, data, fake = run("address", "40 Gillies Avenue", "--json")
        self.assertEqual((code, data["match_status"], data["total_matches"]), (0, "several_matches", 3))
        self.assertEqual({r["territorial_authority"] for r in data["results"]}, {"Auckland", "Hamilton City", "Taupo District"})
        self.assertFalse(any("boundary_sets" in r for r in data["results"]))
        self.assertFalse(any("services2.arcgis.com" in url for url in fake.urls))

    def test_units_elsewhere_keep_a_plain_number_ambiguous(self):
        _, data, _ = run("address", "13 Hobson St", "--json")
        shown = {r["full_address"] for r in data["results"]}
        self.assertIn("13 Hobson Street, Gore", shown)
        self.assertIn("1/13 Hobson Street, Woolston, Christchurch", shown)
        self.assertIn("13-21 Hobson Street, Auckland Central, Auckland", shown)

    def test_unit_forms(self):
        for text in ("2/13 Hobson St, Woolston", "Flat 2, 13 Hobson Street Woolston", "Unit 2/13 Hobson Street, Christchurch"):
            _, data, _ = run("address", text, "--no-areas", "--json")
            self.assertEqual([r["full_address"] for r in data["results"]], ["2/13 Hobson Street, Woolston, Christchurch"], text)
        _, data, _ = run("address", "99/13 Hobson St, Woolston", "--json")
        self.assertEqual((data["match_status"], data["results"]), ("no_match", []))
        self.assertTrue(data["similar"])

    def test_the_letter_on_the_upper_end_of_a_range_counts(self):
        # Regression: 1A-7B and 1A-7 were both answered with 1A-7A as an exact match.
        row = {"address_id": 1, "full_address": "1A-7A Puka Place, Inglewood", "unit": None, "address_number": 1, "address_number_suffix": "A", "address_number_high": 7,
               "full_road_name": "Puka Place", "road_name": "Puka", "suburb_locality": "Inglewood", "town_city": None, "territorial_authority": "New Plymouth District",
               "address_lifecycle": "Current"}
        for text, count in (("1A-7A Puka Place", 1), ("1a - 7a Puka Pl, Inglewood", 1), ("1A-7B Puka Place", 0), ("1A-7 Puka Place", 0), ("1-7A Puka Place", 0)):
            matches, similar = cli.match_addresses(cli.parse_address(text), [row])
            self.assertEqual((len(matches), len(similar)), (count, 1 - count), text)

    def test_a_councils_spelling_of_a_flat_or_letter_is_found(self):
        # Regression: Dunedin's own "2 - 1 Green Street" was read only as the range 2 to 1, and "Unit 2 - 38" was refused.
        def found(text, *rows):
            base = {"address_number_suffix": None, "address_number_high": None, "unit": None, "full_road_name": "Green Street", "road_name": "Green",
                    "suburb_locality": "Mosgiel", "town_city": None, "territorial_authority": "Dunedin City", "address_lifecycle": "Current", "lat": -45.9, "lon": 170.3}
            source = [{**base, "address_id": n, **row} for n, row in enumerate(rows)]
            with patch.object(cli, "rows", return_value=source), patch.object(cli, "data_date", return_value=None):
                return cli.cmd_address(cli.argparse.Namespace(text=text, no_areas=True, limit=20))

        flat = {"full_address": "2/1 Green Street, Mosgiel", "unit": "2", "address_number": 1}
        for text in ("2 - 1 Green Street Mosgiel", "2-1 Green Street, Mosgiel", "Unit 2 - 1 Green Street", "Flat 2-1 Green St"):
            data = found(text, flat, {"full_address": "2 Green Street, Mosgiel", "address_number": 2})
            self.assertEqual([r["full_address"] for r in data["results"]], ["2/1 Green Street, Mosgiel"], text)
        self.assertIn("unit or flat 2 at number 1", found("2 - 1 Green Street", flat)["notes"][0])
        lettered = {"full_address": "15/30A Green Street, Mosgiel", "unit": "15", "address_number": 30, "address_number_suffix": "A"}
        for text in ("15 - 30 A Green Street", "15 - 30 A, Green Street", "15 \u2013 30A Green Street", "15/30 A, Green Street"):
            self.assertEqual(found(text, lettered)["match_status"], "one_match", text)
        for dash in "\u2010\u2011\u2012\u2013\u2014\u2212":
            self.assertEqual(found(f"2 {dash} 1 Green Street", flat)["match_status"], "one_match", dash)
        self.assertEqual(found("30 A Green Street", {**lettered, "unit": None})["match_status"], "one_match")
        # "12-16" can be a range or flat 12 at 16. Both are listed when both exist. Regression: "2-38 Geddis Street" hid flat 2/38.
        span = {"full_address": "12-16 Green Street, Mosgiel", "address_number": 12, "address_number_high": 16}
        unit = {"full_address": "12/16 Green Street, Mosgiel", "unit": "12", "address_number": 16}
        for text in ("12-16 Green Street", "12 - 16 Green Street"):
            self.assertEqual(found(text, span, unit)["total_matches"], 2, text)
            self.assertIn("unit or flat 12 at number 16", found(text, unit)["notes"][0], text)
            alone = found(text, span)
            self.assertEqual((alone["match_status"], [n for n in alone["notes"] if "more than one way" in n]), ("one_match", []), text)

        # The number itself, in the town asked for, is listed ahead of the same road elsewhere.
        near = found("1 - 183 Green Street, Mosgiel", *({"full_address": f"1 Green Street, A{n}", "address_number": 1, "suburb_locality": f"A{n}", "territorial_authority": "Auckland"} for n in range(30)),
                     {"full_address": "183 Green Street, Mosgiel", "address_number": 183})
        self.assertEqual((near["match_status"], near["similar"][0]["full_address"]), ("no_match", "183 Green Street, Mosgiel"))

    def test_an_apostrophe_can_be_left_out(self):
        # Regression: only O'... and ...'s were tried, so "DUrville" found nothing.
        for text, road in (("4 DUrville Place", "D'Urville Place"), ("4 D Urville Pl", "D'Urville Place"), ("4 d\u2019urville place", "D'Urville Place"), ("4 D\u00b4Urville Place", "D'Urville Place"), ("3 Tonu\u02bbu Court", "Tonu'u Court"),
                           ("3 O Connell St", "O'Connell Street"), ("3 O' Connell St", "O'Connell Street"), ("3 Bacons Lane", "Bacon's Lane"),
                           ("3 NorEast Drive", "Nor'East Drive"), ("3 Nor East Dr", "Nor'East Drive"), ("3 Tonuu Court", "Tonu'u Court"), ("3 Peep O'Day Road", "Peep O' Day Road")):
            parsed = cli.parse_address(text)
            source = road.replace("'", "''").lower()
            self.assertTrue(any(source.startswith(p.lower()) for p in cli.road_prefixes(parsed)), text)
            row = {"full_road_name": road, "road_name": road.rsplit(" ", 1)[0], "suburb_locality": "Kelvin Grove", "town_city": None, "territorial_authority": "Palmerston North City"}
            self.assertEqual(cli.road_and_locality(parsed["tokens"] + ["kelvin", "gr"], row), (True, True), text)
            self.assertFalse(cli.road_and_locality(cli.tokens("Durham Street"), row)[0])

    def test_wrong_suburb_is_not_quietly_matched(self):
        _, data, _ = run("address", "40 Gillies Avenue, Newmarket", "--json")
        self.assertEqual((data["match_status"], data["results"]), ("no_match", []))
        self.assertIn("40 Gillies Avenue, Epsom, Auckland", [r["full_address"] for r in data["similar"]])

    def test_wrong_road_type_is_not_matched(self):
        _, data, _ = run("address", "40 Gillies Crescent, Epsom", "--json")
        self.assertEqual(data["match_status"], "no_match")

    def test_no_town_given_is_flagged(self):
        _, data, _ = run("address", "13 Hobson Avenue", "--no-areas", "--json")
        self.assertEqual(data["match_status"], "one_match")
        self.assertIn("confirm the town", " ".join(data["notes"]))

    def test_limit_reports_what_was_left_out(self):
        _, data, _ = run("address", "40 Gillies Avenue", "--limit", "1", "--json")
        self.assertEqual((len(data["results"]), data["total_matches"], data["truncated"]), (1, 3, True))

    def test_spelling(self):
        self.assertEqual(cli.tokens("Mt Eden Rd"), cli.tokens("Mount Eden Road"))
        self.assertEqual(cli.tokens("St Heliers"), cli.tokens("Saint Heliers"))
        self.assertEqual(cli.tokens("SH1"), cli.tokens("State Highway 1"))
        self.assertEqual(cli.tokens("Ōtorohanga"), cli.tokens("Otorohanga"))
        self.assertIn("O''Connor", cli.road_prefixes(cli.parse_address("3 OConnor St")))
        self.assertEqual(cli.parse_address("5 State Highway 1000")["tokens"], ["sh", "1000"])

    def test_bad_input(self):
        for text in ("Gillies Avenue, Epsom", "PO Box 12, Epsom", "40", ""):
            code, data, fake = run("address", text, "--json")
            self.assertEqual((code, data["error"]["type"], fake.urls), (2, "invalid_input", []), text)


class PlaceTests(unittest.TestCase):
    def test_same_name_lists_all(self):
        _, data, _ = run("place", "The Pinnacles", "--json")
        self.assertEqual(data["match_status"], "several_matches")
        self.assertEqual({r["name"] for r in data["results"]}, {"The Pinnacles"})

    def test_macrons_and_dual_names(self):
        _, data, _ = run("place", "Taupo", "--json")
        self.assertEqual({r["name"] for r in data["results"]}, {"Taupō"})
        _, data, _ = run("place", "Aoraki", "--json")
        self.assertIn("Aoraki/Mount Cook", {r["name"] for r in data["results"]})

    def test_a_dual_name_matches_with_any_spacing_round_the_slash(self):
        """Regression: "Aoraki / Mount Cook" was not found, because the source writes it without spaces."""
        for text in ("Aoraki / Mount Cook", "Aoraki/ Mount Cook", "Aoraki/Mt Cook"):
            _, data, fake = run("place", text, "--no-areas", "--json")
            self.assertIn("Aoraki/Mount Cook", {r["name"] for r in data["results"]}, text)
            asked = urllib.parse.unquote_plus(fake.urls[0])
            for form in ("Aoraki/Mount Cook", "Aoraki / Mount Cook"):
                self.assertIn(f"name LIKE '{cli.like_pattern(form)}'", asked, text)

    def test_name_without_a_location(self):
        self.assertIsNone(FIXTURE["places"][-1]["geometry"])
        name = FIXTURE["places"][-1]["attributes"]["name"]
        code, data, _ = run("place", name, "--json")
        self.assertEqual((code, data["results"][0]["lat"], data["results"][0]["areas_status"]), (0, None, "unavailable"))


class PointTests(unittest.TestCase):
    def test_failed_layer_is_named(self):
        code, data, _ = run("point", "--lat", "-36.87", "--lon", "174.77", "--json", break_layer="General_Electorates")
        self.assertEqual((code, data["results"][0]["areas_status"]), (0, "partial"))
        failed = [s["boundary_set"] for s in data["results"][0]["boundary_sets"] if s["status"] == "unavailable"]
        self.assertEqual(failed, ["General Electorates 2025"])
        _, text, _ = run("point", "--lat", "-36.87", "--lon", "174.77", break_layer="General_Electorates")
        self.assertIn("INCOMPLETE", text)

    def test_all_layers_down_is_an_error(self):
        code, data, _ = run("point", "--lat", "-36.87", "--lon", "174.77", "--json", break_layer="services2")
        self.assertEqual((code, data["error"]["type"], data["results"]), (5, "upstream_unavailable", []))

    def test_bad_points(self):
        for lat, lon, word in (("174.77", "-36.87", "swapped"), ("nan", "174", "outside"), ("51.5", "0", "outside")):
            code, data, _ = run("point", f"--lat={lat}", f"--lon={lon}", "--json")
            self.assertEqual(code, 2)
            self.assertIn(word, data["error"]["message"])


class SourceTests(unittest.TestCase):
    def test_changed_column_fails(self):
        code, data, _ = run("address", "40 Gillies Avenue, Epsom", "--json", drop="full_address")
        self.assertEqual((code, data["error"]["type"], data["results"]), (6, "schema_failure", []))

    def test_cut_off_list_is_never_returned(self):
        code, data, _ = run("address", "40 Gillies Avenue", "--json", truncated=True)
        self.assertEqual((code, data["results"]), (2, []))

    def test_down_is_not_empty(self):
        code, data, _ = run("address", "40 Gillies Avenue", "--json", break_layer="Addresses")
        self.assertEqual((code, data["error"]["type"]), (5, "upstream_unavailable"))

    def test_people_in_the_source_never_reach_the_output(self):
        for argv in (("address", "40 Gillies Avenue"), ("address", "40 Gillies Avenue, Epsom"), ("place", "Taupo"),
                     ("point", "--lat", "-36.87", "--lon", "174.77")):
            for mode in ((), ("--json",)):
                code, data, _ = run(*argv, *mode, extra=FORBIDDEN)
                self.assertEqual(code, 0)
                self.assertNotIn("Jane Example", json.dumps(data))
        requested = set(cli.ADDRESS_FIELDS) | set(cli.PLACE_FIELDS)
        self.assertFalse([f for f in requested if "owner" in f or f.startswith("info_")])


if __name__ == "__main__":
    unittest.main()
