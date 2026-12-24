#!/usr/bin/env python3
"""Check ACTmapi page integrity, filters and coordinate order."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures


def pages():
    index = dict(objectIdFieldName="OBJECTID", objectIds=[f["attributes"]["OBJECTID"] for f in SAMPLE])
    return [index, dict(features=deepcopy(SAMPLE[:2]), spatialReference={"wkid": 4326}, exceededTransferLimit=True),
            dict(features=deepcopy(SAMPLE[2:]), spatialReference={"wkid": 4326})]


def check(code, *argv, data=None):
    out = io.StringIO()
    with patch.object(cli, "SIZE", 2), patch.object(cli.nzfetch, "fetch_json", side_effect=data or pages()), redirect_stdout(out):
        assert cli.main(list(argv) or ["--json"]) == code, out.getvalue()[:360]
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    assert check(0)["meta"]["latest_data"] == "2026-09-29T12:44:52+00:00"
    assert check(0, "--kind", "school", "--format=json")["results"][0]["stop_id"] == "4964"
    assert check(0, "--stop-id", "4971", "--format", "json")["meta"]["returned"] == 1
    d = check(0, "--name", "gungahlin", "--bbox", "149,-36,150,-35", "--format", "geojson")
    assert d["features"][0]["geometry"]["coordinates"] == [149.13549556506257, -35.185587139990254]
    for key, value in (("--stop-id", "9999999"), ("--name", "xxx"), ("--name", ""),
                       ("--bbox", "nan,-36,148,-35"), ("--kind", "train")):
        check(2, key, value, "--json")
    for field, value in (("DATE_GTFS_EXTRACTED", 100), ("STOP_ID", "4971"), ("STOP_NAME", ""),
                         ("STOP_TYPE", "Unknown"), ("WHEELCHAIR_BOARDING", False)):
        data = pages()
        data[2]["features"][0]["attributes"][field] = value
        check(6, data=data)
    for page in [pages()[1], dict(error={}), dict(features=[], spatialReference={"wkid": 4326}),
                 dict(pages()[2], exceededTransferLimit=True)]:
        check(6, data=pages()[:2] + [page])
    check(4, data=[cli.nzfetch.Blocked("403")])
    check(5, data=pages()[:2] + [cli.nzfetch.FetchError("timeout")])
    limited = check(4, data=[cli.nzfetch.RateLimited("HTTP 429", retry_after="50")])
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
