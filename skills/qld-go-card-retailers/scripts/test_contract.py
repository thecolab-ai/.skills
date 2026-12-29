#!/usr/bin/env python3
"""Offline check of service labels, coordinates, GeoJSON and source failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, BOX, fixtures


def check(code, *flags, service="top-up", box=BOX, rows=SAMPLE, failure=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", return_value=rows, side_effect=failure), redirect_stdout(out):
        assert cli.main([service, "--bbox", box, *(flags or ["--json"])]) == code, out.getvalue()[:300]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith("https://")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    for flags in (("--json",), ("--format", "json"), ("--format=json",)):
        data = check(0, *flags)
        assert data["results"] == SAMPLE and data["meta"]["latest_data"] is None
        assert data["meta"]["source_url"].endswith("/-27.466/-27.471/153.029/153.023/1/2?_format=json")
    geo = check(0, "--format", "geojson")
    assert geo["type"] == "FeatureCollection" and geo["features"][0]["properties"] == SAMPLE[0]
    assert geo["features"][0]["geometry"]["coordinates"] == [153.023, -27.466]
    for service, number, name in (("buy", "1", "Buy"), ("refund", "4", "Refund"), ("expiry", "5", "Change expiry date")):
        row = dict(SAMPLE[0], service=number, service_product=name + " go card")
        assert check(0, service=service, rows=[row])["meta"]["service"] == name + " go card"
    for box in ("1,2,3", "1,2,3,4", "nan,1,1,1", "181,1,182,2", "1,1,1,1", "1,2,1.1,1.9"):
        check(2, "--format=geojson", box=box)
    check(2, service="unknown")
    # The finder sends a bare array, so nothing tells an empty box from a failed lookup.
    for flags in (("--json",), ("--format", "geojson")):
        assert "Retailers in this box unknown" in check(6, *flags, rows=[])["error"]["message"]
    check(6, rows=SAMPLE * 2)
    check(6, rows={"next": "page2", "rows": SAMPLE})
    for key, value in (("id", ""), ("product", "4"), ("address", None), ("service_product", "Buy go card"),
                       ("service", "1"), ("latitude", "-29"), ("longitude", "nan")):
        check(6, rows=[dict(SAMPLE[0], **{key: value})])
    check(4, failure=cli.nzfetch.Blocked("403"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
