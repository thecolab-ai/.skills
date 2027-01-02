#!/usr/bin/env python3
"""Offline tests on recorded park assets, then the repository contract."""
from datetime import datetime
from pathlib import Path
import re
import sys
from unittest.mock import patch

import arcgis
import cli
from fake_arcgis import Service, check_failures, fixture, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

LISTS = fixture("lists.json")
FURNITURE, BUILDINGS = LISTS
NOW = datetime(2026, 12, 30, 20, 0, tzinfo=arcgis.NZ)
BAYS = ("--board", "Hibiscus and Bays")


def select(path, features, query):
    """The parts of a where clause and distance search these commands use."""
    where = query["where"]
    for column, value in re.findall(r"\b(LOCALBOARD|SITE) = '(.*?)'", where):
        features = [f for f in features if f["attributes"][column] == value]
    for column, values in re.findall(r"\b(AssetGroup|AssetType) IN \((.*?)\)", where):
        features = [f for f in features if f["attributes"][column] in re.findall("'(.*?)'", values)]
    patterns = re.findall(r"UPPER\(SITEDESCRIPTION\) LIKE '%(.*?)%'(?= AND|\))", where)
    if patterns:
        assert "OR SITEDESCRIPTION LIKE" in where
        tests = [re.compile(re.escape(p).replace("_", ".").replace("%", ".*")) for p in patterns]
        features = [f for f in features if (name := f["attributes"]["SITEDESCRIPTION"] or "") and (
            all(test.search(name.upper()) for test in tests) or "\u00c4" in name or "\u00c5" in name)]
    if "geometry" in query:
        assert query["geometryType"] == "esriGeometryPoint" and query["units"] == "esriSRUnit_Meter"
        lon, lat = map(float, query["geometry"].split(","))
        features = [f for f in features if arcgis.distance_m(lat, lon, f["geometry"]["y"], f["geometry"]["x"]) <= int(query["distance"])]
    return features


def service():
    return Service(LISTS, select)


def names(data):
    return [row["name"] for row in data["results"]]


def check():
    code, data = invoke(cli.main, service(), "parks", "--has", "bbq", "--has", "toilet", "--has", "playground", *BAYS)
    assert code == 0 and names(data) == ["Browns Bay Beach Reserve", "Mairangi Bay Beach Reserve"]
    assert data["results"][1]["found"]["toilet"] == {
        "count": 1, "label": "Public Toilet", "description": "Mairangi Bay Beach Public Toilets", "lat": -36.738863, "lon": 174.756318}
    assert data["results"][0]["found"]["toilet"]["count"] == 2 and not data["meta"]["partial"]
    assert data["meta"]["latest_data"].startswith("2026-12-19") and len(data["meta"]["sources"]) == 2
    page = invoke(cli.main, service(), "parks", "--has", "bbq", *BAYS, "--limit", "1", "--offset", "1")[1]
    assert names(page) == ["Mairangi Bay Beach Reserve"] and page["meta"]["matched"] == 2 and len(page["meta"]["sources"]) == 1

    # A barbecue marked closed is never a match, and the answer says why the park is missing.
    code, data = invoke(cli.main, service(), "parks", "--has", "bbq", "--name", "outhwaite")
    assert code == 0 and data["results"] == [] and "marked closed: Outhwaite Park" in str(data["meta"]["warnings"])
    data = invoke(cli.main, service(), "parks", "--has", "bbq", "--has", "shower", "--name", "outhwaite")[1]
    assert "marked closed" not in str(data["meta"]["warnings"])
    # Exclusive playgrounds do not match, and ones with no stated access are named.
    data = invoke(cli.main, service(), "parks", "--has", "playground", "--board", "Devonport Takapuna")[1]
    assert data["results"] == [] and "not stated" not in str(data["meta"]["warnings"])
    data = invoke(cli.main, service(), "parks", "--has", "playground", "--board", "\u014ctara-Papatoetoe")[1]
    assert data["results"] == [] and "not stated: Aorere Park" in str(data["meta"]["warnings"])
    # Agility gear filed as fitness equipment is dog agility.
    assert names(invoke(cli.main, service(), "parks", "--has", "dog-agility", "--board", "Whau")[1]) == ["Craigavon Park"]
    assert invoke(cli.main, service(), "parks", "--has", "fitness", "--board", "Whau")[1]["results"][0]["found"]["fitness"]["count"] == 4

    near = ("--lat", "-36.7387", "--lon", "174.7562")
    data = invoke(cli.main, service(), "parks", "--has", "bbq", *near, "--within", "5000")[1]
    assert names(data) == ["Mairangi Bay Beach Reserve", "Browns Bay Beach Reserve"]
    assert data["results"][0]["nearest_m"] < 20 and data["results"][0]["found"]["bbq"]["distance_m"] < 20
    assert names(invoke(cli.main, service(), "parks", "--has", "bbq", *near)[1]) == ["Mairangi Bay Beach Reserve"]
    # A record with no park number cannot be matched. Its place is given, and it is not a changed source.
    code, data = invoke(cli.main, service(), "parks", "--has", "fitness", "--lat", "-36.76", "--lon", "174.74", "--within", "5000")
    assert code == 0 and data["results"] == [] and data["meta"]["skipped"] == 1  # it is the only record there
    assert "without a park: fitness at -36.7" in str(data["meta"]["warnings"])
    data = invoke(cli.main, service(), "parks", "--has", "fitness", "--has", "bbq", *near, "--within", "5000")[1]
    assert data["meta"]["skipped"] == 1 and data["meta"]["partial"]

    for text in ("te kawai", "Te K\u0101wai"):  # garbled in the source
        assert invoke(cli.main, service(), "park", text)[1]["results"][0]["name"] == "Te K\u0101wai", text
    one = invoke(cli.main, service(), "park", "10326")[1]["results"][0]
    assert sum(item["marked_closed"] for item in one["items"]) == 3 and one["local_board"] == "Waitemata"
    assert "MARKED CLOSED" in invoke(cli.main, service(), "park", "outhwaite", json_output=False)[1]
    code, data = invoke(cli.main, service(), "park", "Hogwarts")
    assert code == 0 and data["results"] == [] and "No park of that name" in data["meta"]["warnings"][0]
    assert invoke(cli.main, service(), "park", "10011")[1]["results"] == []  # a library is not a park
    many = service()
    for number, feature in enumerate(many.layers[BUILDINGS]["features"]):
        feature["attributes"].update(SITE=str(number), SITEDESCRIPTION=f"Beach {number}")
    code, data = invoke(cli.main, many, "park", "beach")
    assert code == 2 and "parks fit that name" in data["error"]["message"]

    for args in (("--has", "sauna", *BAYS), ("--has", "bbq", "--board", "Karori"), ("--has", "bbq"), ("--has", "bbq", "--lat", "-36.8"),
                 ("--has", "bbq", "--within", "500", *BAYS), ("--has", "bbq", "--name", "!!")):
        assert invoke(cli.main, service(), "parks", *args)[0] == 2, args

    # A few records without a park number are normal. A whole list of them is a changed source.
    blank = service()
    one = blank.layers[BUILDINGS]["features"][0]
    blank.layers[BUILDINGS]["features"] = [{**one, "attributes": {**one["attributes"], "OBJECTID": n, "SITE": None,
                                                                  "AssetType": "Public Toilet"}} for n in range(60)]
    code, data = invoke(cli.main, blank, "parks", "--has", "toilet", "--board", one["attributes"]["LOCALBOARD"])
    assert code == 6 and "park number any more" in data["error"]["message"]

    # An empty answer needs proof that the council still uses the label.
    renamed = service()
    for feature in renamed.layers[FURNITURE]["features"]:
        if feature["attributes"]["AssetGroup"] == "BBQ":
            feature["attributes"]["AssetGroup"] = "Barbecue"
    code, data = invoke(cli.main, renamed, "parks", "--has", "bbq", *BAYS)
    assert code == 6 and "no longer use the label for bbq" in data["error"]["message"]
    assert invoke(cli.main, renamed, "park", "11043")[1]["results"][0]["items"]

    # One list failing leaves a park half read, and a combined search unanswerable.
    half = service()
    half.override = lambda path, query: arcgis.nzfetch.FetchError("timed out") if "Asset_Location" in path else None
    code, data = invoke(cli.main, half, "park", "11043")
    assert code == 0 and data["meta"]["partial"] and data["meta"]["warnings"][0].startswith("Park buildings and playgrounds were NOT read")
    assert "NOT CHECKED" in invoke(cli.main, half, "park", "11043", json_output=False)[1]
    assert invoke(cli.main, half, "parks", "--has", "bbq", "--has", "toilet", *BAYS)[0] == 5

    odd = service()
    odd.layers[BUILDINGS]["features"][2]["geometry"] = None
    code, data = invoke(cli.main, odd, "park", "11043")
    assert code == 0 and data["meta"]["skipped"] == 1 and "Mairangi" in data["meta"]["skipped_records"][0]["name"]

    assert cli.tidy("Reserve \u2013 west") == "Reserve \u2013 west" and cli.tidy("K\u0101wai") == "K\u0101wai"
    for args in (("parks", "--has", "bbq", "--has", "toilet", *BAYS), ("park", "11043")):
        check_failures(cli.main, service(), *args)


if __name__ == "__main__":
    with patch.object(arcgis, "now", return_value=NOW):
        check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
