#!/usr/bin/env python3
"""Offline spatial lookup and failure tests."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import POINT, LINE, check_fixture
from contract_test import audit_skill


def run(argv, replies, expected=0):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", side_effect=replies) as get, redirect_stdout(out):
        assert cli.main(argv) == expected, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.SERVER)
    if expected:
        assert data["results"] == [] and data["error"]["code"] == expected
    return data, [c.args[0] for c in get.call_args_list]


def checks():
    args = ["mobility", "--json"]
    one = {"count": 1}
    data, _ = run(args, [one, POINT])
    assert len(data["results"]) == data["meta"]["total"] == 1 and data["meta"]["paging_complete"]
    assert "latest_data" not in data["meta"] and "date unknown" in data["meta"]["warning"]
    box = ["restrictions", "--bbox", "175.608,-40.36,175.616,-40.353", "--format", "geojson"]
    data, calls = run(box, [one, LINE])
    # The upstream envelope query included a point east of its requested edge.
    outside = deepcopy(POINT)
    outside["features"][0]["geometry"]["coordinates"] = [175.61403831052, -40.354]
    run(args + ["--bbox", "175.611,-40.356,175.614,-40.353"], [one, outside], 2)
    assert all("/8/query?" in url and "geometry=" not in url for url in calls)
    assert cli.crosses([0, 0], [4, 4], (1, 1, 2, 2))
    assert not cli.crosses([0, 0], [4, 4], (1, 3, 2, 4))
    assert cli.crosses([1, 0], [1, 4], (1, 1, 2, 2))
    assert not cli.crosses([0, 0], [0, 4], (1, 1, 2, 2))
    assert data["type"] == "FeatureCollection" and data["features"][0]["properties"]["restriction"] == "P120"
    run(["unknown", "--json"], [], 2)
    run(args + ["--bbox", "1,2,0,1"], [], 2)
    run(box, [{"count": 0}], 6)
    for bad in ([{"count": 0}], [{"count": 2}, POINT], [{"count": 1001}],
                [one, dict(POINT, exceededTransferLimit=True)], [{"error": {"code": 400}}],
                [one, LINE], [{"count": 2}, dict(POINT, features=POINT["features"] * 2)]):
        run(args, bad, 6)
    sample = deepcopy(POINT)
    del sample["features"][0]["properties"]["METERED"]
    run(args, [one, sample], 6)
    sample = deepcopy(LINE)
    line = sample["features"][0]["geometry"]
    line.update(type="MultiLineString", coordinates=[line["coordinates"]])
    run(box, [one, sample])
    line["coordinates"][0][0].reverse()
    run(box, [one, sample], 6)
    run(args, [cli.nzfetch.Blocked("403")], 4)
    run(args, [cli.nzfetch.FetchError("timeout")], 5)
    limited, _ = run(box, [one, cli.nzfetch.RateLimited("HTTP 429", retry_after="15")], 4)
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
