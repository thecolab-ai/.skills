#!/usr/bin/env python3
"""Offline CLI and inventory tests."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, IDS, fixtures
from contract_test import run_contract_test


def check(args, code=0, replies=None):
    out = io.StringIO()
    if "--format" not in args:
        args = [*args, "--json"]
    with patch.object(cli.nzfetch, "fetch_json", side_effect=replies or [IDS, SAMPLE]), redirect_stdout(out):
        assert cli.main(args) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.POINTS
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def main():
    fixtures()
    assert check(["--street", "cuBa"])["meta"]["mapped_spaces"] == 1
    area = check(["--bbox", "174.774,-41.296,174.776,-41.293", "--format", "geojson"])
    assert len(area["features"]) == 1
    assert area["features"][0]["geometry"]["coordinates"] == [174.77493073767965, -41.294612197278774]
    assert check(["--bbox", "1,2,3,4"])["results"] == []
    for args in (["--street", "Missing"], ["--street", ""], ["--bbox", "1,nan,3,4", "--format", "geojson"]):
        check(args, 2)
    for ids, sample in ((IDS, {}), (IDS, {"error": {"code": 500}}), ({"objectIds": []}, SAMPLE),
                        ({"objectIds": [1, 2]}, SAMPLE), (IDS, dict(SAMPLE, exceededTransferLimit=True)),
                        (IDS, dict(SAMPLE, features=[])), (IDS, dict(SAMPLE, features=SAMPLE["features"][:1])),
                        (IDS, dict(SAMPLE, spatialReference={"wkid": 2193}))):
        check([], 6, [ids, sample])
    for key in ("road_id", "class_2", "time_restriction_other_time", "number_of_cars"):
        broken = deepcopy(SAMPLE)
        del broken["features"][1]["attributes"][key]
        check([], 6, [IDS, broken])
    extra = deepcopy(SAMPLE)
    extra["features"][0]["attributes"]["class_other_times"] = "Regular"
    assert check([], 0, [IDS, extra])["results"][0]["restrictions"][-1]["slot"] == "other_times"
    check([], 4, [cli.nzfetch.Blocked("blocked")])
    check([], 5, [IDS, cli.nzfetch.FetchError("timeout")])
    limited = check([], 4, [cli.nzfetch.RateLimited("429", retry_after="120")])
    assert limited["error"]["retry_after"] == "120"
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
