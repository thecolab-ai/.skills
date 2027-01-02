#!/usr/bin/env python3
"""Offline tests on recorded drone zones, then the repository contract."""
from datetime import datetime
from pathlib import Path
import re
import sys
from urllib.parse import quote
from unittest.mock import patch

import arcgis
import cli
from fake_arcgis import Service, check_failures, fixture, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

LAYERS = fixture("layers.json")
RESEARCH, FUN, WORK = LAYERS
NOW = datetime(2026, 12, 30, 20, 0, tzinfo=arcgis.NZ)
COOK = ("at", "--lat", "-43.595", "--lon", "170.141")
CITY = ("at", "--lat", "-41.29", "--lon", "174.78")


def select(path, features, query):
    where = query["where"]
    if "geometry" in query:
        assert query["geometryType"] == "esriGeometryPoint" and query["inSR"] == "4326"
        wanted = {"170.141,-43.595": ["Aoraki"], "175.79,-36.83": ["Cathedral"]}.get(query["geometry"], [])
        if "distance" in query and wanted == ["Cathedral"]:
            wanted = ["Cathedral", "Cook Bluff"]
        return [f for f in features if any(name in f["attributes"]["Name"] for name in wanted)]
    unit = re.fullmatch(r"Conservation_Unit_Number = '(.*)'", where)
    if unit:
        return [f for f in features if f["attributes"]["Conservation_Unit_Number"] == unit[1]]
    for group in where.split(" AND ") if "LIKE" in where else ():
        # LIKE as the service does it: exact letters, _ for one character and % for any run.
        patterns = re.findall(r"LIKE '%(.*?)%'(?= OR |\)|$)", group)
        regex = "|".join(re.escape(pattern).replace("_", ".").replace("%", ".*") for pattern in patterns)
        features = [f for f in features if re.search(regex, f["attributes"]["Name"].upper())]
    return features


def renamed(*names):
    """Every layer holding only areas with these names."""
    made = service()
    for entry in made.layers.values():
        first = entry["features"][0]["attributes"]
        entry["features"] = [{"attributes": {**first, "OBJECTID": n, "NaPALIS_ID": n, "Name": name}}
                             for n, name in enumerate(names, 1)]
    return made


def service():
    return Service(LAYERS, select)


def check():
    code, data = invoke(cli.main, service(), *COOK)
    assert code == 0 and data["results"] == [{
        "relation": "inside", "name": "Aoraki/Mount Cook National Park", "conservation_unit_number": "H36001",
        "napalis_id": 2805070, "zones": {"recreational": "RED", "commercial": "ORANGE", "research": "ORANGE"}}]
    assert data["meta"]["zone_meaning"]["ORANGE"] == "drone use may be suitable"
    assert "not permission" in data["meta"]["warnings"][-1]
    one = invoke(cli.main, service(), *COOK, "--use", "commercial")[1]
    assert one["results"][0]["zones"] == {"commercial": "ORANGE"} and len(one["meta"]["sources"]) == 1
    near = invoke(cli.main, service(), "at", "--lat", "-36.83", "--lon", "175.79", "--within", "1000")[1]["results"]
    assert [(row["relation"], row["name"][:4]) for row in near] == [("inside", "Cath"), ("nearby", "Cook")]

    code, data = invoke(cli.main, service(), *CITY)
    assert code == 0 and data["results"] == [] and "no classification" in data["meta"]["warnings"][0]
    assert not data["meta"]["partial"]

    # Macrons, case and apostrophes do not matter to a name search.
    for name, found in (("cathedral COVE", 1), ("Arthurs Pass", 1), ("arthur's pass", 1), ("pukaki", 1), ("Hogwarts", 0)):
        code, data = invoke(cli.main, service(), "place", name)
        assert code == 0 and len(data["results"]) == found, name
    assert len(invoke(cli.main, service(), "unit", "s26022")[1]["results"]) == 2
    assert invoke(cli.main, service(), "unit", "ZZ1")[1]["results"] == []
    assert invoke(cli.main, service(), "place", "??")[0] == 2 and invoke(cli.main, service(), "unit", " ")[0] == 2
    assert invoke(cli.main, service(), *COOK, "--use", "fishing")[0] == 2
    # Published names a plain search must reach: an apostrophe after the first letter, and several macrons.
    names = ("D'Urville Island Scenic Reserve", "Kākāpōtahi Ecological Area", "Conservation Area Ōkūkū Riverbed", "Ross Creek")
    for name, found in (("D'Urville Island", 0), ("durville", 0), ("kakapotahi", 1), ("Okuku", 2), ("ross", 3)):
        code, data = invoke(cli.main, renamed(*names), "place", name)
        assert code == 0 and [row["name"] for row in data["results"]] == [names[found]], name
    # A short name with few consonants does not drown in others: "Otira" once fitted 1,112 names and was refused.
    crowd = renamed("Otira River", *(f"Historic Reserve {n}" for n in range(6)))
    with patch.object(cli, "MOST", 3):
        code, data = invoke(cli.main, crowd, "place", "Otira")
        assert code == 0 and [row["name"] for row in data["results"]] == ["Otira River"]
    # The whole of a long name still fits in an address.
    for words in ("Aoraki Mount Cook National Park", "Conservation Area Aoraki Mount Cook Road and Hooker River and Tasman R"):
        assert len(quote(arcgis.like("Name", arcgis.words(words, "x")))) <= arcgis.LONGEST
    # The map covers the Chatham, Kermadec and subantarctic islands. Swapped coordinates are still an error.
    for lat, lon in (("-43.95", "-176.55"), ("-29.27", "-177.92"), ("-52.54", "169.15")):
        assert invoke(cli.main, service(), "at", "--lat", lat, "--lon", lon)[0] == 0
    for lat, lon in (("170.1", "-43.6"), ("-43.6", "-43.6"), ("-43.6", "174.7E"), ("-33", "151")):
        assert invoke(cli.main, service(), "at", "--lat", lat, "--lon", lon)[0] == 2
    # An odd area nearby does not hide the zone at the point.
    beside = service()
    for entry in beside.layers.values():
        next(f for f in entry["features"] if "Cook Bluff" in f["attributes"]["Name"])["attributes"]["Name"] = "Cook Bluff"
    for feature in beside.layers[FUN]["features"]:
        if feature["attributes"]["Name"] == "Cook Bluff":
            feature["attributes"]["recreational_zoning"] = None
    data = invoke(cli.main, beside, "at", "--lat", "-36.83", "--lon", "175.79", "--within", "1000", "--use", "recreational")[1]
    assert [row["zones"] for row in data["results"]] == [{"recreational": "ORANGE"}] and data["meta"]["skipped"] == 1

    with patch.object(cli, "MOST", 2):
        code, data = invoke(cli.main, service(), "place", "reserve")
        assert code == 2 and "Add another word" in data["error"]["message"]

    # One layer failing leaves its use blank and says so. It never borrows another use's zone.
    for reply in (arcgis.nzfetch.Blocked("HTTP 403"), arcgis.nzfetch.FetchError("timed out"), {"error": {"code": 400}}):
        half = service()
        half.override = lambda path, query: reply if FUN in path else None
        code, data = invoke(cli.main, half, *COOK)
        assert code == 0 and data["meta"]["partial"] and data["results"][0]["zones"]["recreational"] is None
        assert data["meta"]["warnings"][0].startswith("The recreational zones were NOT read")
        assert "NOT KNOWN" in invoke(cli.main, half, *COOK, json_output=False)[1]
        assert invoke(cli.main, half, *COOK, "--use", "recreational")[0] in (4, 5, 6)
    gone = service()
    gone.layers[WORK]["features"] = []
    data = invoke(cli.main, gone, *CITY)[1]
    assert data["meta"]["partial"] and "commercial zones were NOT read" in data["meta"]["warnings"][0]
    lost = service()
    lost.layers[WORK]["features"] = [f for f in lost.layers[WORK]["features"]
                                     if f["attributes"]["Conservation_Unit_Number"] != "S26022"
                                     or "Allen" in f["attributes"]["Name"]]
    data = invoke(cli.main, lost, "unit", "S26022")[1]
    assert data["meta"]["partial"] and "missing from one" in data["meta"]["warnings"][0]

    odd = service()
    for feature in odd.layers[FUN]["features"]:
        if "Allen" in feature["attributes"]["Name"]:
            feature["attributes"]["recreational_zoning"] = None
        elif "Lowes" in feature["attributes"]["Name"]:
            feature["attributes"]["recreational_zoning"] = "PURPLE"
    data = invoke(cli.main, odd, "unit", "S26022")[1]
    assert data["meta"]["partial"] and data["meta"]["skipped"] == 1
    assert [row["zones"]["recreational"] for row in data["results"]] == [None, "PURPLE"]
    assert "PURPLE" in str(data["meta"]["warnings"])

    for args in (COOK, ("place", "Cathedral"), ("unit", "H36001")):
        check_failures(cli.main, service(), *args)


if __name__ == "__main__":
    with patch.object(arcgis, "now", return_value=NOW):
        check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
