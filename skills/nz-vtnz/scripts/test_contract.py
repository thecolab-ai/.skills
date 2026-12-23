#!/usr/bin/env python3
"""Offline branch selection and failure checks."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, NOW, fixtures


def run(code, *argv, data=SAMPLE, failure=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", return_value=data, side_effect=failure), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = NOW
        assert cli.main(list(argv)) == code, out.getvalue()
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] == cli.SOURCE and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def check():
    fixtures()
    data = run(0, "--query", "maia", "--format", "json")
    assert data["results"][0]["address"] == "1 Test Lane"
    assert run(0, "--service", "example SERVICE", "--format=json")["meta"]["returned"] == 1
    geo = run(0, "--bbox", "174,-42,175,-41", "--format", "geojson")
    feature, = geo["features"]
    assert feature["geometry"]["coordinates"] == [174.78, -41.27]
    assert feature["properties"]["alerts"] == ["Notice See conditions"]
    for flag, value in (("--query", "unknown"), ("--service", "  "), ("--service", "Example"),
                        ("--region", "other"), ("--bbox", "1,2,3,4"), ("--bbox", "nan,2,3,4")):
        run(2, flag, value, "--json")
    run(6, "--json", data={})
    for key in ("region", "mapbox", "services", "alert", "contact_info"):
        bad = deepcopy(SAMPLE)
        del bad["data"][1]["attributes"][key]
        run(6, "--json", "--query", "maia", data=bad)
    for key, value in (("slug", "test-maia"), ("updatedAt", "2099-01-01T00:00:00Z"),
                       ("alert", [{"heading": "Notice", "desc": [{"type": "unexpected"}]}])):
        bad = deepcopy(SAMPLE)
        bad["data"][1]["attributes"][key] = value
        run(6, "--format=json", data=bad)
    for field in ("pageCount", "total", "page"):
        bad = deepcopy(SAMPLE)
        bad["meta"]["pagination"][field] = 3
        run(6, "--json", data=bad)
    run(4, "--json", failure=cli.nzfetch.Blocked("403"))
    run(5, "--format", "geojson", failure=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, "--json", failure=limited)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    check()
    print("[PASS] fixture VTNZ selection, alerts, paging, maps and failures")
