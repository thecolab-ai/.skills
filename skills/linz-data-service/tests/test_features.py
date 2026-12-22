#!/usr/bin/env python3
"""Offline tests for the address layer, the parcel timeout and owner-name safety."""
import contextlib
import importlib.util
import io
import json
import sys
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("linz_features_cli", ROOT / "scripts/cli.py")
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)

RURAL_BOX = "175.4199,-37.9701,175.4201,-37.9699"
# Real public records, trimmed: a Waikato farm parcel, and Highwic, a public historic house in Epsom.
RECORDS = {
    "LINZ_NZ_Primary_Parcels": ("Polygon", {
        "OBJECTID": 383214, "id": 6610888, "appellation": "Lot 5 DP 307842", "affected_surveys": "DP 307842, SO 416845",
        "parcel_intent": "Fee Simple Title", "topology_type": "Primary", "statutory_actions": None,
        "land_district": "South Auckland", "titles": "30670", "survey_area": 2484550, "calc_area": 2486626,
        "Shape__Area": 2486625.5, "Shape__Length": 7719.9, "GlobalID": "g"}),
    "LINZ_NZ_Addresses": ("Point", {
        "OBJECTID": 1074589, "address_id": 1132912, "full_address": "40 Gillies Avenue, Epsom, Auckland",
        "full_address_number": "40", "unit": None, "full_road_name": "Gillies Avenue", "suburb_locality": "Epsom",
        "town_city": "Auckland", "territorial_authority": "Auckland", "address_lifecycle": "Current"}),
    "LINZ_NZ_Property_Titles": ("Polygon", {
        "OBJECTID": 1273350, "id": 3008396, "title_no": "NA44C/607", "status": "LIVE", "type": "Freehold",
        "land_district": "North Auckland", "issue_date": 286761600000, "guarantee_status": "Guarantee",
        "estate_description": "Fee Simple, 1/2, Lot 1 Deposited Plan 28262, 11,166 m2", "number_owners": 1,
        "spatial_extents_shared": "T"}),
    "LINZ_NZ_Property_Boundaries": ("Polygon", {
        "OBJECTID": 2344156, "source": "NZ Unit of Property", "source_id": "940bf58f", "valuation_reference": "00003-00601020000",
        "legal_description": "Lot 1 DP 28262", "title_no": "NA44C/607, NA44C/608", "title_type": "Freehold",
        "territorial_authority": "Auckland", "area": 11166.6, "parcel_id": "4703028"}),
    "LINZ_NZ_Building_Outlines": ("Polygon", {name: 1 for name in getattr(cli, "LAYER_FIELDS", {}).get("building-outlines", ("OBJECTID",))}),
}
OWNER = {"owners": "Jane Example", "owner_name": "Jane Example", "registered_proprietor": "Jane Example"}


class Mirror:
    """The LINZ mirror as measured on 22 Dec 2026: slow on a spatial query with a small record count."""

    def __init__(self, extra=None, drop=None, lose_features=False):
        self.extra, self.drop, self.lose = extra or {}, drop, lose_features

    def __call__(self, url, data=None, **_):
        parsed = urllib.parse.urlparse(url)
        name = parsed.path.split("/services/")[1].split("/")[0]
        shape, record = RECORDS[name]
        record = {**record, **self.extra}
        record.pop(self.drop, None)
        params = dict(urllib.parse.parse_qsl(data.decode() if data else parsed.query))
        if not parsed.path.endswith("/query"):
            return {"name": name, "geometryType": f"esriGeometry{shape}", "objectIdField": "OBJECTID", "maxRecordCount": 2000,
                    "fields": [{"name": key} for key in record], "editingInfo": {"dataLastEditDate": 1796188493679}}
        if params.get("returnCountOnly") == "true":
            return {"count": 1}
        if params.get("returnIdsOnly") == "true":
            return {"objectIdFieldName": "OBJECTID", "objectIds": [record["OBJECTID"]]}
        if "geometry" in params and int(params.get("resultRecordCount", 2000)) < 1000:
            raise cli.nzfetch.FetchError("The read operation timed out")
        coordinates = [174.7745882, -36.8716482] if shape == "Point" else [[[174, -37], [175, -37], [175, -36], [174, -37]]]
        feature = {"type": "Feature", "geometry": {"type": shape, "coordinates": coordinates}, "properties": record}
        return {"type": "FeatureCollection", "features": [] if self.lose else [feature]}


def run(*argv, **mirror):
    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", Mirror(**mirror)), patch.object(sys, "argv", ["cli.py", *argv]), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            cli.main()
            code = 0
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class FeatureTests(unittest.TestCase):
    def test_regression_rural_parcel_lookup_does_not_time_out(self):
        code, out, err = run("features", "primary-parcels", "--bbox", RURAL_BOX, "--limit", "5", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["records"][0]["properties"]["appellation"], "Lot 5 DP 307842")

    def test_regression_addresses_are_accepted(self):
        code, out, err = run("features", "addresses", "--bbox", "174.774,-36.872,174.775,-36.871", "--json")
        self.assertEqual(code, 0, err)
        record = json.loads(out)["records"][0]
        self.assertEqual(record["properties"]["full_address"], "40 Gillies Avenue, Epsom, Auckland")
        self.assertEqual(record["geometry"]["type"], "Point")

    def test_titles_and_boundaries_at_a_point(self):
        code, out, _ = run("features", "titles", "--lat", "-36.8716", "--lon", "174.7746", "--json")
        data = json.loads(out)
        self.assertEqual((code, data["records"][0]["properties"]["issue_date"]), (0, "1979-02-02"))
        self.assertEqual(data["point"], {"lat": -36.8716, "lon": 174.7746})
        code, out, _ = run("features", "property-boundaries", "--lat", "-36.8716", "--lon", "174.7746", "--json")
        self.assertEqual((code, json.loads(out)["records"][0]["properties"]["title_no"]), (0, "NA44C/607, NA44C/608"))

    def test_no_owner_name_can_be_output(self):
        for dataset in cli.FEATURE_LAYERS:
            for mode in ((), ("--json",), ("--format", "geojson")):
                code, out, err = run("features", dataset, "--bbox", RURAL_BOX, *mode, extra=OWNER)
                self.assertEqual(code, 0, err)
                self.assertNotIn("Jane Example", out + err)
            allowed = [f for f in cli.LAYER_FIELDS[dataset] if "owner" in f or "proprietor" in f]
            self.assertEqual(allowed, ["number_owners"] if dataset == "titles" else [])

    def test_changed_or_lost_data_fails(self):
        self.assertEqual(run("features", "titles", "--bbox", RURAL_BOX, "--json", drop="title_no")[0], 6)
        code, out, _ = run("features", "titles", "--bbox", RURAL_BOX, "--json", lose_features=True)
        self.assertEqual((code, out), (6, ""))

    def test_area_arguments(self):
        for argv in (("titles",), ("titles", "--lat", "-36"), ("titles", "--lat", "nan", "--lon", "174"),
                     ("titles", "--bbox", RURAL_BOX, "--lat", "-36", "--lon", "174"), ("addresses", "--lat", "-36", "--lon", "174")):
            self.assertEqual(run("features", *argv)[0], 2, argv)


if __name__ == "__main__":
    unittest.main()
