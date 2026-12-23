#!/usr/bin/env python3
"""Deterministic register and input checks."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, LAYER, IDS, fixtures, NOW, POINT
from contract_test import run_contract_test


def check(args, code=0, replies=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_json", side_effect=replies or [LAYER, IDS, SAMPLE]):
        clock.now.return_value = NOW
        assert cli.main(args) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def main():
    fixtures()
    for fmt in (["--json"], ["--format", "json"], ["--format=json"]):
        assert len(check(POINT + fmt)["results"]) == 2
        check(fmt, 2)
    box = ["--bbox", "174.762,-36.849,174.765,-36.847"]
    assert "esriGeometryEnvelope" in check(box + ["--json"])["meta"]["source_url"]
    for args in (["--point", "181,0"], ["--point", "nan,12"], ["--point", "a,b"], POINT + box,
                 ["--bbox", "1,2,3,4"], ["--bbox", "1,2,3,1"]):
        check([*args, "--json"], 2)
    geom = {"type": "Polygon", "coordinates": [[[174, -37], [175, -37], [174, -36], [174, -37]]]}
    geo = {"type": "FeatureCollection", "crs": {"properties": {"name": "EPSG:4326"}},
           "features": [{"type": "Feature", "properties": f["attributes"], "geometry": geom}
                        for f in SAMPLE["features"]]}
    mode = POINT + ["--format", "geojson"]
    assert len(check(mode, 0, [LAYER, IDS, geo])["features"]) == 2
    geom["coordinates"][0].pop()
    check(mode, 6, [LAYER, IDS, geo])
    args = POINT + ["--json"]
    empty = check(args, 0, [LAYER, {"objectIds": []}, {"features": []}])
    assert "unknown" in empty["meta"]["notice"] and empty["results"] == []
    check(args, 2, [LAYER, {"objectIds": list(range(101))}])
    for date in (1797018252347, 1799018252347, None):
        check(args, 6, [{"editingInfo": {"dataLastEditDate": date}}])
    for sample in ({}, {"error": {"code": 500}}, dict(SAMPLE, exceededTransferLimit=True),
                   dict(SAMPLE, features=[]), dict(SAMPLE, features=SAMPLE["features"][:1])):
        check(args, 6, [LAYER, IDS, sample])
    for key in ("speedLimitZoneVariableSpeed", "whenEffective", "speedLimitZoneValue", "legalReference"):
        broken = deepcopy(SAMPLE)
        del broken["features"][1]["attributes"][key]
        check(args, 6, [LAYER, IDS, broken])
    check(args, 4, [cli.nzfetch.Blocked("blocked")])
    check(args, 5, [LAYER, IDS, cli.nzfetch.FetchError("timeout")])
    limited = check(args, 4, [cli.nzfetch.RateLimited("429", retry_after="120")])
    assert limited["error"]["retry_after"] == "120"
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
