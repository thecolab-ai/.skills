#!/usr/bin/env python3
"""Exercise council points, filtering and failures offline."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))


def run(*args, page=PAGE, count=2, code=0, failure=None):
    output = io.StringIO()
    argv = list(args) if "--format" in args else [*args, "--json"]
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_json", side_effect=failure or [{"count": count}, page]):
        assert cli.main(argv) == code
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] == cli.LAYER and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    data = run()
    assert data["meta"]["total"] == 2 and data["meta"]["paging_complete"]
    assert "date unknown" in data["meta"]["note"]
    first, second = data["results"]
    assert "30th April" in second["hours"] and second["flags"]["left"] is None
    assert first["location"] == "20 Anzac Avenue" and "Changing Places" in first["facility"]
    assert run("--require", "right", "--require", "baby")["results"] == [first]
    assert run("--location", "SQUARE")["results"] == [first]
    geo = run("--bbox", "170.5,-45.876,170.51,-45.875", "--format", "geojson")
    assert geo["type"] == "FeatureCollection" and geo["features"][0]["properties"]["object_id"] == 4
    assert geo["meta"]["total"] == 1 and geo["meta"]["layer_total"] == 2
    for args in (["--location", "Thomas", "--require", "left"], ["--require", "foo"], ["--location", ""],
                 ["--location", "missing"], ["--page", "2"], ["--bbox", "1,2,0,1"]):
        run(*args, code=2)
    for count in (0, 1, 3, 1001):
        run(count=count, code=6)
    for page in ({}, dict(PAGE, features=[]), dict(PAGE, exceededTransferLimit=True), dict(PAGE, next="2"),
                 dict(PAGE, features=PAGE["features"][:1] * 2), {"error": {"code": 400}}):
        run(page=page, code=6)
    for key, value in (("BABY", "Y"), ("LOCATION", None), ("HOURS", False)):
        bad = deepcopy(PAGE)
        bad["features"][1]["properties"][key] = value
        run("--location", "Square", page=bad, code=6)
    bad = deepcopy(PAGE)
    del bad["features"][0]["properties"]["ACCESSIBLE_L"]
    run(page=bad, code=6)
    bad = deepcopy(PAGE)
    bad["features"][0]["geometry"]["coordinates"].reverse()
    run(page=bad, code=6)
    run(failure=cli.nzfetch.Blocked("403"), code=4)
    run(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="15")
    assert run(failure=limited, code=4)["error"]["retry_after"] == "15"


if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
