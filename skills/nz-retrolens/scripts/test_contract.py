#!/usr/bin/env python3
"""Offline tests on recorded photo frames, then the repository contract."""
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

LAYERS = fixture("frames.json")
NAME = next(iter(LAYERS))
NOW = datetime(2026, 12, 30, 20, 0, tzinfo=arcgis.NZ)
PLACE = ("--lat", "-41.2865", "--lon", "174.7762")


def select(path, features, query):
    if "geometry" in query:
        assert query["geometryType"] == "esriGeometryPoint" and query["inSR"] == "4326"
        if query["geometry"] != "174.7762,-41.2865":
            return []
    where = query["where"]
    decades = re.search(r"Decade IN \((.*?)\)", where)
    if decades:
        wanted = re.findall(r"'(.*?)'", decades[1])
        features = [f for f in features if f["attributes"]["Decade"] in wanted]
    if "Scanned = 'Y'" in where:
        features = [f for f in features if f["attributes"]["Scanned"] == "Y"]
    name = re.fullmatch(r"Released_Filename = '(.*)'", where)
    if name:
        features = [f for f in features if f["attributes"]["Released_Filename"] == name[1]]
    return features


def service():
    return Service(LAYERS, select)


def check():
    code, data = invoke(cli.main, service(), "frames", *PLACE)
    assert code == 0 and data["meta"]["matched"] == 7 and not data["meta"]["partial"]
    # The service lists undated frames first.
    assert data["results"][0]["date_taken"] is None and data["results"][0]["survey"] == "9124"
    first = data["results"][1]
    # Midnight UTC in the source. A New Zealand conversion must not move the day.
    assert first["date_taken"] == "1938-01-31" and first["scale"] == 7900 and first["survey"] == "70"
    assert first["thumbnail_url"] == cli.FILES + "/SN70/CROWN_70_E_7/thumbnail.jpg"
    assert first["details_url"].endswith("/SN70/CROWN_70_E_7/metadata.json")
    unscanned = [row for row in data["results"] if not row["scanned"]]
    assert len(unscanned) == 1 and unscanned[0]["thumbnail_url"] is None and unscanned[0]["file_name"] is None

    page = invoke(cli.main, service(), "frames", *PLACE, "--limit", "2", "--offset", "3")[1]
    assert [row["file_name"] for row in page["results"]] == ["CROWN_572_A_14", None]
    assert page["meta"]["more_available"] and page["meta"]["matched"] == 7
    assert invoke(cli.main, service(), "frames", *PLACE, "--limit", "2", "--offset", "6")[1]["meta"]["more_available"] is False
    capped = service()
    capped.cap = 2
    assert len(invoke(cli.main, capped, "frames", *PLACE)[1]["results"]) == 7

    code, data = invoke(cli.main, service(), "flights", *PLACE)
    assert code == 0 and [row["survey"] for row in data["results"]] == ["70", "572", "1743", "C8625", "25047", "9124"]
    assert data["results"][0]["frames"] == 2 and data["meta"]["frames_over_point"] == 7
    assert data["results"][2]["scanned_frames"] == 0 and data["results"][2]["example_thumbnail_url"] is None
    assert data["results"][-1]["date_taken"] is None

    for given in ("1950s", "1950", "1950S"):
        rows = invoke(cli.main, service(), "frames", *PLACE, "--decade", given)[1]["results"]
        assert [row["survey"] for row in rows] == ["572"]
    both = invoke(cli.main, service(), "frames", *PLACE, "--decade", "1930s", "--decade", "1980s")[1]
    assert both["meta"]["matched"] == 3
    assert len(invoke(cli.main, service(), "frames", *PLACE, "--scanned")[1]["results"]) == 6
    for bad in ("1920s", "2010s", "1955", "fifties"):
        assert invoke(cli.main, service(), "frames", *PLACE, "--decade", bad)[0] == 2, bad
    assert invoke(cli.main, service(), "frames", "--lat", "51.5", "--lon", "-0.1")[0] == 2

    for command in ("frames", "flights"):
        code, data = invoke(cli.main, service(), command, "--lat", "-36.85", "--lon", "174.76")
        assert code == 0 and data["results"] == [] and not data["meta"]["partial"]
        assert "no frame over that point" in data["meta"]["warnings"][0]
        hollow = service()
        hollow.layers[NAME]["features"] = []
        assert invoke(cli.main, hollow, command, *PLACE)[0] == 6

    one = invoke(cli.main, service(), "frame", "crown_c8625_c_3")[1]["results"]
    assert len(one) == 1 and one[0]["photo_type"] == "COLOUR" and "/SNC8625/" in one[0]["thumbnail_url"]
    none = invoke(cli.main, service(), "frame", "CROWN_0_A_0")
    assert none[0] == 0 and none[1]["results"] == [] and "no frame named" in none[1]["meta"]["warnings"][0]
    assert invoke(cli.main, service(), "frame", "x' OR 1=1")[0] == 2

    # One odd record is named and left out. The rest still answer.
    odd = service()
    odd.layers[NAME]["features"][2]["attributes"]["Survey"] = None
    odd.layers[NAME]["features"][3]["attributes"]["Released_Filename"] = "../../elsewhere"
    code, data = invoke(cli.main, odd, "frames", *PLACE)
    assert code == 0 and len(data["results"]) == 6 and data["meta"]["skipped"] == 1 and data["meta"]["partial"]
    assert data["meta"]["skipped_records"][0]["name"] == "CROWN_70_E_8"
    assert data["results"][2]["thumbnail_url"] is None

    for args in (("frames", *PLACE), ("flights", *PLACE), ("frame", "CROWN_70_E_7")):
        check_failures(cli.main, service(), *args)


if __name__ == "__main__":
    with patch.object(arcgis, "now", return_value=NOW):
        check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
