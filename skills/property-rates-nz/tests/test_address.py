#!/usr/bin/env python3
"""Offline tests for rates --address, using trimmed real rows for public buildings."""
import contextlib
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cli  # noqa: E402
import councils  # noqa: E402

PEOPLE = {"OwnerName": "Jane Example", "RATEPAYER": "Jane Example", "HolderName": "Jane Example", "RATES_BALANCE": 987654321,
          "Legal_Description": "Jane Example", "LEGAL": "Jane Example", "rates_legal": "Jane Example", "LegalDescriptions": "Jane Example"}
DUNEDIN = {"Formatted_address": "50A The Octagon Dunedin     ", "VGNumber": "27160-02400-A   ", "Rateable_Value": 22860000.0,
           "Total_rates": 286234.22, "Rateable_Year": "2026-2027   ", "Area_Ha": 0.4877, "Land_Use_Descript": "Commercial : Offices  "}
STRATFORD = {"Property_Address": "63 Miranda Street STRATFORD", "Assessment": "1209013000", "Capital_Value": 1550000, "Land_Value": 455000,
             "Total_Rates": 7765.35, "District_Rates": 7054.92, "Regional_Rates": 710.43, "Valuation_Date": "01/07/2026", "Land_Area": 0.35}


def place(status="one_match", area="Stratford District", number=63, road="Miranda", unit=None, suffix=None, high=None):
    row = {"full_address": f"{number}{f'-{high}' if high else ''} {road} Street", "address_number": number, "address_number_high": high, "address_number_suffix": suffix, "unit": unit,
           "road_name": road, "full_road_name": road if road == "The Octagon" else f"{road} Street", "territorial_authority": area, "lat": -39.34, "lon": 174.28}
    count = {"one_match": 1, "several_matches": 2, "no_match": 0}[status]
    return {"meta": {"source_url": "https://services.arcgis.com/", "publisher": "LINZ", "retrieved_at": "2026-12-22T00:00:00Z"},
            "results": [row] * count, "match_status": status, "total_matches": count, "similar": [] if count else [row],
            "total_similar": 0 if count else 1, "notes": []}


def compare(address, shown, dash_is_unit=False):
    """The LINZ row always has the full road name. These tests are about the rest, so it is filled in."""
    return councils.compare_address({"full_road_name": f"{address['road_name']} Street", **address}, shown, dash_is_unit)


def run(rows, found=None, code=0, argv=("rates", "--address", "63 Miranda Street, Stratford", "--json"), **layer):
    def fetch(url, **_):
        if isinstance(rows, Exception):
            raise rows
        if "/query?" not in url:
            return {"editingInfo": {"dataLastEditDate": 1785186866539}}
        return {"features": [{"attributes": row} for row in rows], **layer}

    done = SimpleNamespace(returncode=code, stdout=json.dumps(found or place()), stderr="")
    out, err = io.StringIO(), io.StringIO()
    with patch.object(councils.subprocess, "run", return_value=done), patch.object(councils.nzfetch, "fetch_json", fetch), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        result = cli.main(list(argv))
    return result, out.getvalue(), err.getvalue()


class AddressTests(unittest.TestCase):
    def test_changed_layer_is_not_an_outage(self):
        fetch = councils.nzfetch
        for error, expected in ((fetch.UnexpectedReply("HTTP 404 from x"), 6), (fetch.UnexpectedReply("invalid JSON"), 6), (fetch.FetchError("timed out"), 5), (fetch.Blocked("HTTP 403"), 4)):
            self.assertEqual(run(error)[0], expected, error)
        for reply, expected in (({"code": 400}, 6), ({"code": 404}, 6), ("no", 6), ({"code": 500}, 5)):
            self.assertEqual(run([], error=reply)[0], expected, reply)

    def test_values_units_and_provenance(self):
        code, out, _ = run([STRATFORD])
        data = json.loads(out)
        row = data["results"][0]
        self.assertEqual((code, data["lookup_status"], row["capital_value"], row["annual_rates"]), (0, "found", 1550000, 7765.35))
        self.assertEqual((row["land_area_m2"], row["address_check"], data["terms"]), (3500, "same", "CC BY 4.0"))
        self.assertEqual(data["data_edited"], "2026-07-27")
        self.assertTrue(data["source_url"].startswith("https://services.arcgis.com/") and data["retrieved_at"].endswith("Z"))

    def test_no_person_or_balance_can_be_output(self):
        for council in councils.COUNCILS:
            row = {source: None for source, _ in council["fields"].values()}
            for mode in ((), ("--json",)):
                code, out, err = run([{**PEOPLE, **row}], place(area=council["areas"][0]), argv=("rates", "--address", "x", *mode))
                self.assertEqual(code, 0, err)
                self.assertNotIn("Jane Example", out + err)
                self.assertNotIn("987654321", out + err)
            for source, _ in council["fields"].values():
                self.assertNotRegex(source.lower(), r"owner|payer|holder|occupier|balance|legal")

    def test_several_addresses_are_listed_not_chosen(self):
        code, out, _ = run(AssertionError("no council call expected"), place("several_matches"))
        data = json.loads(out)
        self.assertEqual((code, data["lookup_status"], data["results"], data["total_candidates"]), (0, "several_addresses", [], 2))
        code, out, _ = run(AssertionError("no council call expected"), place("no_match"))
        self.assertEqual((code, json.loads(out)["lookup_status"]), (0, "address_not_found"))

    def test_a_flat_does_not_stand_for_the_plain_number(self):
        # Regression: 63 Miranda Street was answered with the value of 2/63 when that was the only LINZ address there.
        found = place(unit="2")
        found["results"][0] |= {"full_address": "2/63 Miranda Street", "match": "unit, letter or range at this number"}
        code, out, _ = run(AssertionError("no council call expected"), found)
        data = json.loads(out)
        self.assertEqual((code, data["lookup_status"], data["results"], data["candidates"][0]["full_address"]), (0, "only_part_of_number", [], "2/63 Miranda Street"))
        text = run(AssertionError("no council call expected"), found, argv=("rates", "--address", "x"))[1]
        self.assertIn("not a LINZ address", text)
        self.assertIn("2/63 Miranda Street", text)
        found["results"][0]["match"] = "exact"
        self.assertEqual(json.loads(run([{**STRATFORD, "Property_Address": "2/63 Miranda Street"}], found)[1])["lookup_status"], "found")

    def test_every_rating_unit_is_listed_and_mismatches_are_marked(self):
        found = place(area="Dunedin City", number=50, road="The Octagon")
        data = json.loads(run([DUNEDIN, {**DUNEDIN, "Formatted_address": "50 The Octagon Dunedin", "Total_rates": None}], found)[1])
        self.assertEqual([r["address_check"] for r in data["results"]], ["same", "different"])
        self.assertIsNone(data["results"][0]["annual_rates"])
        self.assertIn("2 rating units", " ".join(data["notes"]))

    def test_a_neighbours_value_is_not_passed_off_as_the_address(self):
        found = place(unit="2")
        rows = [{**STRATFORD, "Property_Address": "1/63 Miranda Street"}]
        self.assertEqual(json.loads(run(rows, found)[1])["lookup_status"], "different_address")
        self.assertIn("NOT THIS ADDRESS", run(rows, found, argv=("rates", "--address", "x"))[1])

    def test_one_number_does_not_stand_for_a_range(self):
        # Regression: 63-65 was answered with the value of a rating unit listed only as 63.
        for shown, status in (("63 Miranda Street", "different_address"), ("65 Miranda Street", "different_address"),
                              ("63-65 Miranda Street", "found"), ("61 - 67 Miranda Street", "found"), ("63-64 Miranda Street", "different_address")):
            data = json.loads(run([{**STRATFORD, "Property_Address": shown}], place(high=65))[1])
            self.assertEqual(data["lookup_status"], status, shown)
        # One number inside the council's range is still that land.
        self.assertEqual(json.loads(run([{**STRATFORD, "Property_Address": "61-65 Miranda Street"}])[1])["lookup_status"], "found")

    def test_no_top_level_status_key(self):
        # scripts/run_skill.py reads a top-level "status" other than "ok" as a failure.
        self.assertNotIn("status", json.loads(run([STRATFORD])[1]))

    def test_zero_and_missing_values_are_unknown(self):
        data = json.loads(run([{**STRATFORD, "Capital_Value": 0}])[1])
        self.assertIsNone(data["results"][0]["capital_value"])
        self.assertEqual(data["results"][0]["zero_in_source"], ["capital_value"])
        self.assertIn("capital value: unknown", run([{**STRATFORD, "Capital_Value": 0}], argv=("rates", "--address", "x"))[1])
        empty = dict.fromkeys(STRATFORD)
        self.assertEqual(json.loads(run([empty])[1])["lookup_status"], "found_without_values")
        self.assertEqual(json.loads(run([])[1])["lookup_status"], "no_rating_unit")

    def test_failures_are_errors(self):
        broken = {k: v for k, v in STRATFORD.items() if k != "Capital_Value"}
        self.assertEqual(run([broken])[0:2], (6, ""))
        self.assertEqual(run(councils.nzfetch.FetchError("timed out"))[0:2], (5, ""))
        self.assertEqual(run(councils.nzfetch.Blocked("403"))[0:2], (4, ""))
        code, out, err = run([STRATFORD], place(area="Wellington City"))
        self.assertEqual((code, out), (7, ""))
        self.assertIn("Wellington City", err)
        self.assertEqual(run([], {"error": {"message": "down"}}, code=5)[0:2], (5, ""))
        with patch.object(councils, "PLACE_CLI", Path("/nowhere/cli.py")):
            code, _, err = run([STRATFORD])
        self.assertEqual(code, 3)
        self.assertIn("nz-place", err)

    def test_cut_off_list_is_partial(self):
        data = json.loads(run([STRATFORD], exceededTransferLimit=True)[1])
        self.assertTrue(data["truncated"])
        self.assertIn("partial", " ".join(data["notes"]))

    def test_address_comparison(self):
        base = {"address_number": 13, "address_number_suffix": None, "unit": "2", "road_name": "Hobson"}
        for shown, answer in (("2/13 Hobson Street", "same"), ("Unit 2/13 Hobson St", "same"), ("3/13 Hobson Street", "different"),
                              ("13 Hobson Street", "different"), ("2/13 Other Road", "different"), ("Hobson Street", "unknown"), (None, "unknown")):
            self.assertEqual(compare(base, shown), answer, shown)

    def test_a_dash_can_split_a_flat_from_its_number(self):
        # Regression: "2 - 1 Green Street" is how Dunedin and New Plymouth write 2/1, and it was read as another address.
        flat = {"address_number": 1, "unit": "2", "road_name": "Green"}
        for shown, answer in (("2 - 1 Green Street Mosgiel", "same"), ("2 \u2013 1 Green Street Mosgiel", "same"), ("3 - 1 Green Street Mosgiel", "different"), ("2 - 1 A Green Street", "different"),
                              ("1 Green Street Mosgiel", "different"), ("2/1 Green Street", "same"), ("Unit 2 - 1 Green Street", "same"), ("Unit 2, 1 Green Street", "same")):
            for dash_is_unit in (True, False):
                self.assertEqual(compare(flat, shown, dash_is_unit), answer, shown)
        lettered = {"address_number": 71, "unit": "51L", "road_name": "Barrett", "full_road_name": "Barrett Road"}
        self.assertEqual(compare(lettered, "51 L - 71 Barrett Road, NEW PLYMOUTH", True), "same")
        # The whole of number 16 is not flat 12's, whichever way the council writes it.
        whole = {"address_number": 16, "road_name": "Union"}
        self.assertEqual(compare(whole, "12 - 16 Union Street", True), "different")
        self.assertEqual(compare(whole, "12 - 16 Union Street"), "unknown")
        self.assertEqual(compare(whole, "12-16 Union Street"), "same")
        self.assertEqual(compare({**whole, "unit": "12"}, "12 - 16 Union Street"), "same")
        both = {"address_number": 136, "address_number_high": 138, "road_name": "High", "full_address": "136-138 High Street, Hawera"}
        self.assertEqual(compare(both, "136 - 138 High Street, Hawera 4610"), "same")
        found = place(area="Dunedin City", number=1, road="Green", unit="2")
        data = json.loads(run([{**DUNEDIN, "Formatted_address": "2 - 1 Green Street Mosgiel      "}], found)[1])
        self.assertEqual((data["lookup_status"], data["results"][0]["address_check"]), ("found", "same"))

    def test_a_council_can_leave_out_the_apostrophe(self):
        address = {**place(number=4, road="D'Urville")["results"][0], "full_road_name": "D'Urville Place"}
        for shown, check in (("4 DURVILLE PLACE", "same"), ("4 Durham Place", "different")):
            self.assertEqual(compare(address, shown), check, shown)

    def test_the_whole_road_name_has_to_agree(self):
        # Regression: only "Miranda" was compared, so 63 Miranda Road confirmed a value for 63 Miranda Street.
        def check(name, full, shown, **area):
            return councils.compare_address({"address_number": 63, "road_name": name, "full_road_name": full, **area}, shown)

        for name, full, shown, answer in (
                ("Miranda", "Miranda Street", "63 Miranda Road", "different"), ("Miranda", "Miranda Street", "63 Miranda St STRATFORD", "same"),
                ("Miranda", "Miranda Street", "63 Miranda", "unknown"), ("Miranda", "Miranda Street", "63 Upper Miranda Street", "different"),
                ("Main", "Main Road", "63 Main Road South", "unknown"), ("Main", "Main Road", "63 Main Rd Sth", "unknown"),
                ("Main", "Main Road South", "63 Main Road", "unknown"), ("Main", "Main Road South", "63 MAIN RD STH LEVIN", "same"),
                ("The Octagon", "The Octagon", "63 The Octagon Dunedin", "same"), ("Broadway", "Broadway", "63 Broadway Avenue", "unknown"),
                ("Karoiroa", "Te Ara Karoiroa", "63 Te Ara Karoiroa", "same"), ("3", "State Highway 3", "63 SH3", "same"), ("3", "State Highway 3", "63 State Highway 45", "different"),
                ("Saint Johns", "Saint Johns Road", "63 St Johns Rd", "same"), ("Mount Eden", "Mount Eden Road", "63 Mt Eden Rd", "same")):
            self.assertEqual(check(name, full, shown), answer, (full, shown))
        self.assertEqual(check("Main", "Main Road", "63 Main Road South Dunedin", suburb_locality="South Dunedin"), "same")
        self.assertEqual(check("High", "High Street", "63 High Street LOWER HUTT", town_city="Lower Hutt"), "same")
        self.assertEqual(councils.compare_address({"address_number": 63, "road_name": "Miranda"}, "63 Miranda Street"), "unknown")
        data = json.loads(run([{**STRATFORD, "Property_Address": "63 Miranda Road STRATFORD"}])[1])
        self.assertEqual(data["lookup_status"], "different_address")

    def test_letters_on_a_range_count(self):
        row = {"address_number": 1, "address_number_suffix": "A", "address_number_high": 7, "road_name": "Puka", "full_road_name": "Puka Place", "full_address": "1A-7A Puka Place, Inglewood"}
        for shown, answer in (("1A-7A Puka Place", "same"), ("1A-7B Puka Place", "different"), ("1A-7 Puka Place", "different"), ("1-7 Puka Place", "different")):
            self.assertEqual(compare(row, shown), answer, shown)
        for (number, suffix), shown, answer in (((33, None), "33-33A Achilles Street", "same"), ((33, "A"), "33-33A Achilles Street", "same"),
                                                ((33, "B"), "33-33A Achilles Street", "different"), ((11, "A"), "7-11A Achilles Street", "same"),
                                                ((9, "A"), "7-11 Achilles Street", "different")):
            row = {"address_number": number, "address_number_suffix": suffix, "road_name": "Achilles"}
            self.assertEqual(compare(row, shown), answer, shown)

    def test_a_blank_row_does_not_confirm_another_addresses_value(self):
        # Regression: a row with no address and no values turned "different_address" into "found".
        blank, part = dict.fromkeys(STRATFORD), {**STRATFORD, "Property_Address": "63 Miranda Street"}
        whole = {**STRATFORD, "Property_Address": "63-65 Miranda Street"}
        for rows, status in (([part, blank], "different_address"), ([whole, blank], "found"), ([whole, part], "found"),
                             ([{**whole, "Capital_Value": 0, "Land_Value": 0}, part], "different_address"),
                             ([{**STRATFORD, "Property_Address": None}], "unconfirmed_address"), ([{**STRATFORD, "Property_Address": None}, part], "unconfirmed_address")):
            self.assertEqual(json.loads(run(rows, place(high=65))[1])["lookup_status"], status)
        self.assertIn("ADDRESS NOT CONFIRMED", run([{**STRATFORD, "Property_Address": None}], argv=("rates", "--address", "x"))[1])

    def test_one_square_metre_land_area_is_flagged(self):
        raw = {"capitalValue": "16000000", "area": "1"}
        out = io.StringIO()
        with patch.object(cli, "fetch_rates", return_value=raw), contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["rates", "12344144492", "--json"]), 0)
        self.assertIn("placeholder", json.loads(out.getvalue())["property"]["land_area_note"])


class PlaceContractTests(unittest.TestCase):
    def test_nz_place_still_offers_the_command_used(self):
        done = subprocess.run([sys.executable, str(councils.PLACE_CLI), "address", "--help"], capture_output=True, text=True, timeout=20, check=False)
        self.assertEqual(done.returncode, 0)
        self.assertIn("--no-areas", done.stdout)


if __name__ == "__main__":
    unittest.main()
