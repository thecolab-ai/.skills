#!/usr/bin/env python3
"""Offline CLI and inventory tests."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, IDS, fixtures, NOW
from contract_test import run_contract_test


def check(args, code=0, replies=None):
    out = io.StringIO()
    if not any(arg == "--format" or arg.startswith("--format=") for arg in args):
        args = [*args, "--json"]
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(cli.nzfetch, "fetch_json", side_effect=replies or [IDS, SAMPLE]), redirect_stdout(out):
        clock.now.return_value = NOW
        assert cli.main(args) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.POINTS
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def main():
    fixtures()
    for fmt in (["--format", "json"], ["--format=json"]):
        assert len(check(fmt)["results"]) == 2
        check([*fmt, "--bbox", "invalid"], 2)
        check(fmt, 5, [cli.nzfetch.FetchError("timeout")])
    assert check(["--query", "hospital"])["meta"]["matched_locations"] == 1
    area = check(["--bbox", "172.633,-43.535,172.638,-43.532", "--format", "geojson"])
    assert len(area["features"]) == 1
    assert area["features"][0]["geometry"]["coordinates"] == [172.63512120273262, -43.533898725371344]
    assert check(["--bbox", "1,2,3,4"])["results"] == []
    for args in (["--query", "Missing"], ["--query", ""], ["--bbox", "1,nan,3,4", "--format", "geojson"]):
        check(args, 2)
    for ids, sample in ((IDS, {}), (IDS, {"error": {"code": 500}}), ({"objectIds": []}, SAMPLE),
                        ({"objectIds": [1, 2]}, SAMPLE), (IDS, dict(SAMPLE, exceededTransferLimit=True)),
                        (IDS, dict(SAMPLE, features=[])), (IDS, dict(SAMPLE, features=SAMPLE["features"][:1])),
                        (IDS, dict(SAMPLE, spatialReference={"wkid": 2193}))):
        check([], 6, [ids, sample])
    for key in ("Address", "LastEditDate", "CasualRate", "TotalParkingSpaces"):
        broken = deepcopy(SAMPLE)
        del broken["features"][1]["attributes"][key]
        check([], 6, [IDS, broken])
    bad_count = deepcopy(SAMPLE)
    bad_count["features"][0]["attributes"]["MobilitySpaces"] = -1
    record = check([], 0, [IDS, bad_count])["results"][0]
    assert record["invalid_source_counts"] == {"MobilitySpaces": -1}
    assert record["MobilitySpaces"] is None and record["CasualSpaces"] == 0
    bad_date = deepcopy(SAMPLE)
    bad_date["features"][1]["attributes"]["LastEditDate"] = 4102444800000
    check([], 6, [IDS, bad_date])
    check([], 4, [cli.nzfetch.Blocked("blocked")])
    check([], 5, [IDS, cli.nzfetch.FetchError("timeout")])
    limited = check([], 4, [cli.nzfetch.RateLimited("429", retry_after="120")])
    assert limited["error"]["retry_after"] == "120"
    return run_contract_test(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
