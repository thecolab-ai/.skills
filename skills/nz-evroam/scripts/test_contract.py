#!/usr/bin/env python3
"""Offline CLI and inventory tests."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, LAYER, IDS, fixtures, NOW
from contract_test import run_contract_test


def check(args, code=0, replies=None):
    out = io.StringIO()
    if "--format" not in args:
        args = [*args, "--json"]
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(cli.nzfetch, "fetch_json", side_effect=replies or [LAYER, IDS, SAMPLE]), redirect_stdout(out):
        clock.now.return_value = NOW
        assert cli.main(args) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.POINTS
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def main():
    fixtures()
    assert check(["--query", "ormiston"])["meta"]["matched_sites"] == 1
    area = check(["--bbox", "174.76,-36.88,174.79,-36.86", "--format", "geojson"])
    assert len(area["features"]) == 1
    assert area["features"][0]["geometry"]["coordinates"] == [174.774923, -36.869245]
    assert check(["--bbox", "1,2,3,4"])["results"] == []
    for args in (["--query", "Missing"], ["--query", ""], ["--bbox", "1,nan,3,4", "--format", "geojson"]):
        check(args, 2)
    check(["--plug", "unknown"], 2)
    assert len(check(["--plug", "chademo"])["results"][0]["connectors"]) == 5
    for date in (1797018252347, 1799018252347, None):
        check([], 6, [{"editingInfo": {"dataLastEditDate": date}}])
    check([], 6, [LAYER, {"objectIds": []}])
    for sample in ({}, {"error": {"code": 500}}, dict(SAMPLE, exceededTransferLimit=True),
                   dict(SAMPLE, features=[]), dict(SAMPLE, features=SAMPLE["features"][:1])):
        check([], 6, [LAYER, IDS, sample])
    for key in ("name", "connectorsList", "numberOfConnectors", "hasCarparkCost"):
        broken = deepcopy(SAMPLE)
        del broken["features"][1]["attributes"][key]
        check([], 6, [LAYER, IDS, broken])
    for original, new in (("Count:9", "Count:8"), ("Operative", "Other"), ("32 kW", "32 W"),
                          ("Count:1}", "Count:1},"), ("True", "Yes")):
        broken = json.loads(json.dumps(SAMPLE).replace(original, new))
        check([], 6, [LAYER, IDS, broken])
    check([], 4, [cli.nzfetch.Blocked("blocked")])
    check([], 5, [LAYER, IDS, cli.nzfetch.FetchError("timeout")])
    limited = check([], 4, [cli.nzfetch.RateLimited("429", retry_after="120")])
    assert limited["error"]["retry_after"] == "120"
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
