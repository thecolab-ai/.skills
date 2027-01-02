#!/usr/bin/env python3
"""Offline tests on recorded flood records, then the repository contract."""
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import sys
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import arcgis
import cli
from fake_arcgis import Service, check_failures, fixture, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

LAYERS = fixture("layers.json")
HITS = fixture("hits.json")  # record numbers the live service gave for each point and distance
NOW = datetime(2026, 12, 30, 20, 0, tzinfo=arcgis.NZ)
FEILDING = ("at", "--lat", "-40.2246", "--lon", "175.56791")
MANAWATU = ("at", "--lat", "-40.3057", "--lon", "175.5042")
WHANGANUI = ("at", "--lat", "-39.93", "--lon", "175.06")
DRY = ("at", "--lat", "-40.355", "--lon", "175.611")


def select(path, features, query):
    if "geometry" not in query:
        return features
    assert query["geometryType"] == "esriGeometryPoint" and query["inSR"] == "4326"
    hit = HITS.get(query["geometry"], {}).get(query.get("distance", "inside"), {}).get(path.rsplit("/", 1)[1], [])
    return [f for f in features if next(iter(f["attributes"].values())) in hit]


class Floods(Service):
    """Adds the two calls that cover every layer at once."""
    drop = ()

    def fetch_json(self, url, **options):
        parts = urlsplit(url)
        if not parts.path.endswith(("FeatureServer/layers", "FeatureServer/query")):
            return super().fetch_json(url, **options)
        assert options["allowed_hosts"] == (parts.hostname,) == (arcgis.HOST,) and options["timeout"]
        assert len(url) < 2000, "the live server rejects longer addresses"
        query = {key: values[0] for key, values in parse_qs(parts.query).items()}
        self.calls.append((parts.path, query))
        reply = self.override(parts.path, query) if self.override else None
        if isinstance(reply, Exception):
            raise reply
        if reply is not None:
            return reply
        if parts.path.endswith("layers"):
            return deepcopy({"layers": [{"id": int(key.rsplit("/", 1)[1]), **value["layer"]}
                                        for key, value in self.layers.items()]})
        assert "distance" not in query, "the live service ignores a distance here"
        out = []
        for asked in json.loads(query["layerDefs"]):
            if asked["layerId"] in self.drop:
                continue
            key = next(key for key in self.layers if key.endswith(f"/{asked['layerId']}"))
            found = self.select(key, self.layers[key]["features"], query)
            out.append({"id": asked["layerId"], "count": len(found)} if "returnCountOnly" in query
                       else {"id": asked["layerId"], "features": deepcopy(found)})
        return {"layers": out}


def service():
    return Floods(LAYERS, select)


def layer(made, number):
    return made.layers[next(key for key in made.layers if key.endswith(f"/{number}"))]


def check():
    code, data = invoke(cli.main, service(), *FEILDING)
    assert code == 0 and [(row["event_date"], row["kind"]) for row in data["results"]] == [
        ("2024-10-14", "observed"), ("2004-02-16", "observed")]
    assert data["results"][1]["evidence"] == ["out of channel"] and data["results"][1]["place_label"] == "Oroua / Oroua"
    assert not data["meta"]["partial"] and data["meta"]["latest_data"].startswith("2026-03-19")

    data = invoke(cli.main, service(), *MANAWATU)[1]
    assert [row["kind"] for row in data["results"]] == ["observed", "observed", "indicative", "indicative"]
    assert data["results"][0]["evidence"] == ["Indicative - from Satellite photo", "Flood extent"]
    assert data["results"][1]["evidence"] == ["In Channel"] and "notes that they are unverified" in str(data["meta"]["warnings"])
    assert data["results"][2]["event_date"] is None and data["results"][2]["source_created"] == "1996-01-06"
    wide = invoke(cli.main, service(), *MANAWATU, "--within", "1000")[1]
    assert wide["results"][:4] == data["results"]
    breach = [row for row in wide["results"] if row["kind"] == "breach"]
    assert breach[0]["relation"] == "nearby" and breach[0]["mapped_shapes"] == 2
    assert "typing error" in str(wide["meta"]["warnings"])

    rows = invoke(cli.main, service(), *WHANGANUI, "--within", "500")[1]["results"]
    assert [(r["relation"], r["event_date"]) for r in rows if r["event_label"]] == [
        ("inside", "1998-10-29"), ("nearby", "2004-02-17"), ("nearby", "1998-07-10")]

    code, data = invoke(cli.main, service(), *DRY)
    assert code == 0 and data["results"] == [] and "not proof it stayed dry" in data["meta"]["warnings"][0]
    assert not data["meta"]["partial"]
    assert invoke(cli.main, service(), "at", "--lat", "-36.85", "--lon", "174.76")[0] == 2
    assert invoke(cli.main, service(), *DRY, "--within", "0")[0] == 2

    # Neighbouring districts this council does not map: Waipawa, Ōtaki, Waverley, Tūrangi.
    for lat, lon in (("-39.94", "176.587"), ("-40.80", "175.10"), ("-39.765", "174.63"), ("-38.99", "175.81")):
        assert invoke(cli.main, service(), "at", "--lat", lat, "--lon", lon)[0] == 2, (lat, lon)
    for lat, lon in ((-38.883, 175.26), (-40.622, 175.286), (-40.207, 176.1), (-39.475, 175.67), (-40.34, 175.23), (-39.93, 175.06)):
        assert cli.in_region(lat, lon), (lat, lon)
    # The only shape at the point is odd: that is not "no flooding mapped".
    lone = Floods(LAYERS, lambda path, features, query: features[:1] if "geometry" not in query or path.endswith("/2") else [])
    layer(lone, 2)["features"][0]["attributes"]["Event"] = None
    code, data = invoke(cli.main, lone, *WHANGANUI)
    assert code == 0 and data["results"] == [] and data["meta"]["skipped"] == 1 and data["meta"]["partial"]
    assert "no flooding mapped" not in str(data["meta"]["warnings"]) and "could not be read" in str(data["meta"]["warnings"])

    code, data = invoke(cli.main, service(), "layers")
    assert code == 0 and len(data["results"]) == 20 and sum(not row["searched"] for row in data["results"]) == 1
    assert {row["layer"]: row["event_date"] for row in data["results"]}["20001000 Observed Flooding Extent - Mangatainoka"] == "2000-10"

    assert [cli.layer_date(name) for name in ("1976 Observed", "1990/2004 Observed", "20001000 X", "20041340 X", "Indicative")] == [
        "1976", None, "2000-10", None, None]
    assert [cli.label_date(label) for label in ("10-11 March 1990", "17 Feb 2004", "31 Feb 2004", "autumn")] == [
        "1990-03-10/1990-03-11", "2004-02-17", None, None]

    # A layer that goes quiet, changes or disappears is named, never treated as dry.
    quiet = service()
    quiet.drop = (4,)
    code, data = invoke(cli.main, quiet, *FEILDING)
    assert code == 0 and len(data["results"]) == 1 and data["meta"]["partial"]
    assert "20241014 Observed Flooding Extent - Feilding (no answer)" in data["meta"]["warnings"][0]
    changed = service()
    layer(changed, 11)["layer"]["fields"] = [f for f in layer(changed, 11)["layer"]["fields"] if f["name"] != "Type_2"]
    data = invoke(cli.main, changed, *FEILDING)[1]
    assert data["meta"]["partial"] and "20040216 Observed Flooding Extent (its fields changed)" in data["meta"]["warnings"][0]
    gone = service()
    gone.layers.pop(next(key for key in gone.layers if key.endswith("/22")))
    layer(gone, 19)["layer"]["name"] = "Something else"
    text = invoke(cli.main, gone, *DRY)[1]["meta"]["warnings"][0]
    assert "TeArakura (no longer listed)" in text and "Something else (purpose not known)" in text
    # A new event layer is searched without a code change.
    new = service()
    layer(new, 4)["layer"]["name"] = "20270101 Observed Flooding Extent - Feilding"
    assert invoke(cli.main, new, *FEILDING)[1]["results"][0]["event_date"] == "2027-01-01"

    for reply, asked in ((arcgis.nzfetch.Blocked("HTTP 403"), 1), (arcgis.nzfetch.FetchError("timed out"), 19)):
        half = service()
        half.override = lambda path, query: reply if "distance" in query else None
        code, data = invoke(cli.main, half, *MANAWATU, "--within", "1000")
        assert code == 0 and len(data["results"]) == 4 and data["meta"]["partial"]
        assert "20240216 Breach (nearby search failed)" in data["meta"]["warnings"][0]
        assert sum("distance" in query for _, query in half.calls) == asked

    odd = service()
    layer(odd, 2)["features"][0]["attributes"]["Event"] = None
    for feature in layer(odd, 2)["features"]:
        if feature["attributes"]["Source"] == "Vid 2 Flight":
            feature["attributes"]["Event"] = None
    code, data = invoke(cli.main, odd, *WHANGANUI)
    assert code == 0 and data["meta"]["skipped"] == 1 and data["meta"]["partial"] and len(data["results"]) == 3
    hollow = service()
    for entry in hollow.layers.values():
        entry["features"] = []
    assert invoke(cli.main, hollow, *DRY)[0] == 6 and invoke(cli.main, hollow, "layers")[0] == 6
    moved = service()
    layer(moved, 14)["layer"]["serviceItemId"] = "other"
    assert invoke(cli.main, moved, *DRY)[0] == 6

    for args in (FEILDING, ("layers",)):
        check_failures(cli.main, service(), *args)


if __name__ == "__main__":
    with patch.object(arcgis, "now", return_value=NOW):
        check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
