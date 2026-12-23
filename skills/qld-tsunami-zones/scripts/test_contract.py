#!/usr/bin/env python3
"""Offline QFD map identity, date and intersection checks."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
MAP = dict(operationalLayers=[dict(url=cli.SOURCE, itemId="c8cefa865c7849dabe1cd775e78523ae", visibility=True)])
INFO = dict(name="Tsunami_LGA_AEIP_Data", objectIdField="OBJECTID_1", geometryType="esriGeometryPolygon",
            fields=[dict(name=f) for f in cli.FIELDS], editingInfo=dict(dataLastEditDate=1681698940385))
IDS = dict(objectIdFieldName="OBJECTID_1", objectIds=[37])
BOX = ("--bbox", "146.80,-19.27,146.83,-19.24")
POINT = ("--point", "146.81", "-19.26")


def run(*args, responses=None, code=0):
    out = io.StringIO()
    argv = list(args) if "--format" in args else [*args, "--json"]
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_json",
                                          side_effect=responses or [MAP, INFO, IDS, PAGE]) as fetch:
        assert cli.main(argv) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] == cli.SOURCE and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    else:
        for call in fetch.call_args_list[2:]:
            url = call.args[0]
            assert "inSR=4326" in url and "esriSpatialRelIntersects" in url
            assert ("esriGeometryPoint" if "--point" in args else "esriGeometryEnvelope") in url
    return result


def fixtures():
    data = run(*BOX)
    row, = data["results"]
    assert row["LGA_Name"] == "TOWNSVILLE CITY" and row["Data_Supplied"] == "May 2021"
    assert data["meta"]["total"] == 1 and data["meta"]["paging_complete"]
    assert data["meta"]["latest_data"].startswith("2023-04-17T02:35:40.385")
    page = deepcopy(PAGE)
    ring = [[146.8, -19.3], [146.9, -19.3], [146.8, -19.2], [146.8, -19.3]]
    page["features"][0]["geometry"] = dict(type="MultiPolygon", coordinates=[[ring]])
    geo = run(*POINT, "--format", "geojson", responses=[MAP, INFO, IDS, page])
    assert geo["type"] == "FeatureCollection" and geo["features"][0]["properties"] == row
    ring.pop()
    run(*POINT, "--format", "geojson", responses=[MAP, INFO, IDS, page], code=6)
    empty = run(*BOX, responses=[MAP, INFO, dict(IDS, objectIds=[]), dict(PAGE, features=[])])
    assert not empty["results"] and "Safety unknown" in empty["meta"]["message"]


def hostile():
    for args in [(), (*POINT, *BOX), ("--point", "nan", "-21"), ("--point", "-21", "145"),
                 ("--bbox", "142,-22,142,-21"), ("--bbox", "142,-22,143,-21"), ("--bad",)]:
        run(*args, code=2)
    run(*BOX, responses=[dict(operationalLayers=[])], code=6)
    run(*BOX, responses=[MAP, dict(INFO, fields=[])], code=6)
    run(*BOX, responses=[MAP, dict(INFO, editingInfo=dict(dataLastEditDate=9999999999999))], code=6)
    run(*BOX, responses=[MAP, INFO, IDS, dict(PAGE, exceededTransferLimit=True)], code=6)
    run(*BOX, responses=[MAP, INFO, dict(IDS, objectIds=[40]), PAGE], code=6)
    run(*BOX, responses=[MAP, INFO, IDS, dict(PAGE, features=[])], code=6)
    broken = deepcopy(PAGE["features"][0])
    broken["id"] = broken["properties"]["OBJECTID_1"] = 40
    broken["properties"]["Data_Supplied"] = "April 2099"
    page = dict(PAGE, features=[*PAGE["features"], broken])
    data = run(*BOX, responses=[MAP, INFO, dict(IDS, objectIds=[37, 40]), page])
    assert len(data["results"]) == 1 and data["meta"]["partial"] and data["meta"]["skipped"][0]["id"] == 40
    run(*POINT, code=4, responses=[{"error": {"code": 403}}])
    run(*POINT, code=5, responses=[cli.nzfetch.FetchError("timeout")])
    error = run(*POINT, code=4, responses=[MAP, cli.nzfetch.RateLimited("429", retry_after="60")])
    assert error["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
