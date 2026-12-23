#!/usr/bin/env python3
"""Offline soil map contract, dates, methods and paging."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, check_fixture


def run(expected, response, *args, count=3):
    output = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[{"count": count}, response]), \
            patch.object(cli, "SIZE", 2), redirect_stdout(output):
        assert cli.main(["--bbox", "151.6,-27.8,151.9,-27.3", "--json", *args]) == expected
    data = json.loads(output.getvalue())
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def cases():
    check_fixture()
    run(2, SAMPLE, count=0)
    run(2, SAMPLE, "--page", "3")
    run(2, SAMPLE, "--unknown")
    run(2, SAMPLE, "--bbox", "1,2,1,2")
    run(6, {"error": {"code": 400}})
    run(6, dict(SAMPLE, exceededTransferLimit=False))
    run(6, dict(SAMPLE, features=SAMPLE["features"][:1]))
    run(6, dict(SAMPLE, features=SAMPLE["features"][:1] * 2))
    for key, value in (("obs_date", 4102444800000), ("surf_lw_depth", -1),
                       ("oc_value", None), ("oc_method", ""), ("surf_clay", 110)):
        bad = deepcopy(SAMPLE)
        bad["features"][0]["attributes"][key] = value
        run(6, bad)
    changed = deepcopy(SAMPLE)
    del changed["features"][0]["attributes"]["asc_ord"]
    run(6, changed)
    last = deepcopy(SAMPLE)
    last["features"] = last["features"][:1]
    last["exceededTransferLimit"] = False
    last["features"][0]["attributes"]["oc_method"] = "6Z alternative"
    data = run(0, last, "--page", "2", "--format", "geojson")
    assert data["meta"]["paging_complete"] and data["meta"]["unknown_carbon_units"] == 1
    assert data["features"][0]["properties"]["carbon_unit"] is None
    assert data["features"][0]["geometry"]["coordinates"][0] > 151
    run(4, cli.nzfetch.Blocked("challenge"))
    run(5, cli.nzfetch.FetchError("timeout"))
    assert run(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="15"))["error"]["retry_after"] == "15"


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
