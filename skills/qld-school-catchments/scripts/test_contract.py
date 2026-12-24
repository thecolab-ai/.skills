#!/usr/bin/env python3
"""Offline spatial, completeness, date and network tests."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures

INFO = dict(id=1, name="Primary state school catchments", geometryType="esriGeometryPolygon", maxRecordCount=4000)
IDS = dict(objectIdFieldName="objectid", objectIds=[643])
POINT = ["primary", "--point", "153.0251", "-27.4698"]


def invoke(code, args=POINT, data=SAMPLE, index=IDS, info=INFO, now=datetime(2026, 12, 23)):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_json", side_effect=[info, index, data]) as remote:
        clock.now.return_value = now
        assert cli.main([*args, "--json"]) == code, out.getvalue()[:300]
    result = json.loads(out.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z") and "153.0251" not in result["meta"]["source_url"]
    if code:
        assert result["error"]["code"] == code and not result["results"]
    else:
        url = remote.call_args.args[0]
        assert "outSR=4326" in url and "esriSpatialRelIntersects" in url
        assert ("esriGeometryEnvelope" if "--bbox" in args else "esriGeometryPoint") in url
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    assert invoke(0)["results"][0]["centre_code"] == "0207"
    assert invoke(0, now=datetime(2027, 1, 1))["meta"]["stale"]
    geo = invoke(0, ["primary", "--bbox", "153,-28,154,-27", "--format", "geojson"])
    assert geo["type"] == "FeatureCollection" and geo["features"] == SAMPLE["features"]
    for args in (["primary"], ["unknown"], ["junior", "--point", "-27", "153"],
                 ["senior", "--point", "nan", "-28"], POINT + ["--bbox", "150,-28,151,-27"]):
        invoke(2, args=args)
    invoke(2, index=dict(IDS, objectIds=[]))
    invoke(2, index=dict(IDS, objectIds=None))
    invoke(6, index=dict(IDS, objectIdFieldName="unknown", objectIds=None))
    invoke(6, index={"objectIdFieldName": "objectid"})
    invoke(6, index=dict(IDS, objectIds=False))
    invoke(2, index=dict(IDS, objectIds=list(range(1, 52))))
    invoke(6, index=dict(IDS, objectIds=[643, 111]))
    invoke(6, index=dict(IDS, objectIds=[644]))
    invoke(6, index=dict(IDS, exceededTransferLimit=True))
    invoke(6, data=dict(SAMPLE, features=[]))
    invoke(6, data=dict(error={"code": 400}))
    invoke(6, now=datetime(2026, 7, 21))
    invoke(6, info=dict(INFO, name="Schools"))
    bad = deepcopy(SAMPLE)
    bad["features"][0]["geometry"]["coordinates"][0].pop()
    invoke(6, data=bad)
    invoke(4, info=cli.nzfetch.Blocked("403"))
    invoke(5, data=cli.nzfetch.FetchError("timeout"))
    assert invoke(4, index=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    report["checks"].extend(["spatial", "dates", "id_completeness", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
