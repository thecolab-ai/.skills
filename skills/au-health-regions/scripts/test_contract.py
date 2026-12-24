#!/usr/bin/env python3
"""Offline spatial intersection and outage checks."""
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLES, NOW, POINT, BOX, fixture, check
from contract_test import run_contract_test


def tests():
    check()
    empty = [SAMPLES["mmm"][0], *SAMPLES["empty"]]
    result = fixture("mmm", "--point", "0", "0", samples=empty)
    assert result["error"]["code"] == 2 and result["meta"]["total"] == 0
    for args in [[], ["--point", "nan", "0"], ["--point", "-12", "131"], [*POINT, *BOX],
                 ["--bbox", "0,0,0,1"], ["--bbox=170,0,-170,1"], ["--bbox", "0,inf,1,1"]]:
        assert fixture("phn", *args)["error"]["code"] == 2
    assert fixture("other", *POINT)["error"]["code"] == 2
    assert fixture("mmm", *BOX, today=date(2024, 1, 1))["error"]["code"] == 6
    geo = fixture("mmm", *BOX, "--format=geojson")
    assert geo["type"] == "FeatureCollection" and len(geo["features"]) == 1
    ring, = geo["features"][0]["geometry"]["coordinates"]
    assert ring[0] == ring[-1] == [130.75, -12.5] and ring[2] == [131.1, -12.3]
    for changed in [[], None, "missing", 42]:
        samples = [*SAMPLES["mmm"][:2], changed]
        failed = fixture("mmm", *BOX, samples=samples)
        assert failed["error"]["code"] == 6 and not failed["results"]
    for edit in [lambda x: x[0].update(snippet="no period"), lambda x: x[0].update(url="wrong"),
                 lambda x: x[2]["fields"].pop(), lambda x: x[2].update(exceededTransferLimit=True),
                 lambda x: x[2]["features"].pop(), lambda x: x[2].update(features=[]),
                 lambda x: x[2]["features"][0]["attributes"].update(OBJECTID=5),
                 lambda x: x[1].update(objectIds=[])]:
        samples = deepcopy(SAMPLES["mmm"])
        edit(samples)
        assert fixture("mmm", *BOX, samples=samples)["error"]["code"] == 6
    samples = deepcopy(SAMPLES["mmm"])
    samples[2]["features"][0]["attributes"].pop("MMM_CODE23")
    data = fixture("mmm", *BOX, samples=samples)
    assert data["meta"]["partial"] and "#2" in data["meta"]["skipped"][0] and len(data["results"]) == 2
    replies = iter(SAMPLES["gp"])

    def fetch(url, **kwargs):
        if "/query?" in url:
            assert "geometry=130.8418%2C-12.4634" in url and "inSR=4326" in url
            assert "esriSpatialRelIntersects" in url and "esriGeometryPoint" in url
        return json.dumps(next(replies)).encode(), "application/json", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        assert cli.lookup(["gp", *POINT], NOW)["meta"]["returned"] == 1
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            reply = cli.lookup(["gp", *POINT])
        assert reply["error"]["code"] == code and not reply["results"]
        if exc.retry_after:
            assert reply["error"]["retry_after"] == "20"


if __name__ == "__main__":
    tests()
    print("[PASS] map completeness, coordinates, editions and failures")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
