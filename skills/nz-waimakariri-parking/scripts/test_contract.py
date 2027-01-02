#!/usr/bin/env python3
"""Offline contract, names, map boxes, shapes, odd rows and failures."""
from pathlib import Path
import sys

import cli
import source
from smoke_test import check_fixtures, invoke

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402


def check_input():
    for bad in (("find",), ("find", "free"), ("find", "ev", "--town", "Christchurch"), ("find", "ev", "--town", ""), ("find", "ev", "--street", "Smith Street"),
                ("find", "mobility", "--town", "Oxford", "--street", "High Street"), ("find", "ev", "--bbox", "1,2,3"), ("find", "ev", "--format", "csv")):
        invoke(*bad, code=2)
    long, short = (invoke("find", "all", "--street", s)["results"] for s in ("Percival Street", "percival st"))
    assert long == short and {r["street"] for r in long} >= {"Percival Street", "Percival St"}
    # A place on the map that has none of the kind asked for is a true empty answer.
    empty = invoke("find", "ev", "--town", "Oxford")
    assert empty["results"] == [] and not empty["meta"]["partial"]
    assert len(invoke("find", "motorcycle")["results"]) == 4
    assert any(r["town"] is None for r in invoke("places")["results"])


def check_box():
    assert cli.shape("street section", {"paths": [[[172, -43]]]}) == (None, None)
    assert cli.shape("car park", {"rings": [[[172, -43], [172, -42], [173, -42]]]}) == (None, None)
    assert len(invoke("find", "car-park", "--bbox", "172.65,-43.39,172.67,-43.37")["results"]) == 2
    assert invoke("find", "car-park", "--bbox", "174.7,-41.3,174.8,-41.2")["results"] == []
    # A box inside one car park still finds it.
    found = invoke("find", "car-park", "--bbox", "172.5925,-43.3050,172.5926,-43.3049")["results"]
    assert "Percival Street Carpark" in [r["name"] for r in found]
    areas = invoke("find", "car-park", "--format", "geojson", geojson=True)["features"]
    for f in areas:
        ring = f["geometry"]["coordinates"][0]
        assert f["geometry"]["type"] == "Polygon" and ring[0] == ring[-1]
        assert sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:])) > 0  # GeoJSON outer rings run anticlockwise
    square = [[172.0, -43.0], [172.0, -42.9], [172.1, -42.9], [172.1, -43.0], [172.0, -43.0]]
    hole = [[172.02, -42.98], [172.04, -42.98], [172.04, -42.96], [172.02, -42.96], [172.02, -42.98]]
    assert len(cli.shape("car park", {"rings": [square, hole]})[0]["coordinates"]) == 2
    other = [[x + 1, y] for x, y in square]
    assert cli.shape("car park", {"rings": [square, other]})[0]["type"] == "MultiPolygon"


def check_odd_rows():
    missing = invoke("find", "car-park", change=lambda d: d["7"]["features"][0]["attributes"].pop("parking_fees"))
    assert missing["results"][0]["fee"] is None
    missing = invoke("find", "ev", change=lambda d: d["5"].update(features=[]))
    assert missing["meta"]["partial"]
    invoke("find", "ev", change=lambda d: d["layers"].update(error={"code": 400}), code=6)
    invoke("places", change=lambda d: d["6"].update(success=False), code=6)
    odd = [r for r in invoke("find", "time-limit")["results"] if r["time_limit"] == "15"]
    assert len(odd) == 1 and odd[0]["time_limit_minutes"] is None
    # The word None in the source is not a type.
    assert not any(r["restriction"] == "None" for r in invoke("find", "all")["results"])
    lost = invoke("find", "ev", change=lambda d: [f.pop("geometry") for f in d["5"]["features"][:20]])
    everything = invoke("find", "all", change=lambda d: d["5"]["features"][0].pop("geometry"))
    assert len(lost["results"]) == 4
    assert everything["meta"]["partial"] and everything["meta"]["skipped_count"] == 1 and "layer 5 row" in everything["meta"]["skipped"][0]
    undated = invoke("find", "ev", change=lambda d: d["layers"]["layers"][0].update(description=""))
    assert "latest_data" not in undated["meta"] and "no longer says" in undated["meta"]["warnings"][0]


def check_failures():
    invoke("find", "ev", change=lambda d: [d[k].update(features=[]) for k in "567"], code=6)
    invoke("find", "ev", change=lambda d: [f["attributes"].pop("time_limit") for f in d["6"]["features"]], code=6)
    invoke("find", "ev", change=lambda d: d["7"].pop("features"), code=6)
    invoke("find", "ev", change=lambda d: d["6"].update(error={"code": 400, "message": "Failed"}), code=6)
    invoke("find", "ev", change=lambda d: d["6"].update(error={"code": 500, "message": "Error"}), code=5)
    invoke("find", "ev", change=lambda d: d["5"].update(exceededTransferLimit=True), code=6)
    invoke("places", fail=source.nzfetch.FetchError("timeout"), code=5)
    invoke("find", "ev", "--format", "geojson", fail=source.nzfetch.UnexpectedReply("HTTP 404"), code=6)
    limited = invoke("find", "ev", fail=source.nzfetch.RateLimited("429", retry_after="45"), code=4)
    assert limited["error"]["retry_after"] == "45"


if __name__ == "__main__":
    check_fixtures()
    check_input()
    check_box()
    check_odd_rows()
    check_failures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
