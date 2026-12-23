#!/usr/bin/env python3
"""Exercise council park fields and map coverage offline."""
from copy import deepcopy
import json
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())

    def check(data, *args, stamp=1759276517829, total=3):
        replies = [{"editingInfo": {"dataLastEditDate": stamp}}, {"count": total}, data]
        with patch.object(cli.nzfetch, "fetch_json", side_effect=replies):
            return cli.lookup(list(args))

    d = check(sample)
    assert d["meta"]["latest_data"].startswith("2025-09-30T23:55:17")
    assert d["meta"]["returned"] == d["meta"]["total"] == 3
    assert d["results"][0]["off_leash_time"] == "between 4:30pm and 9:30am"
    assert d["results"][0]["prohibited_areas"] == "Playground"
    assert check(sample, "--find", "2011")["results"][0]["park"] == "Beare Park"
    for term in ("Roseberr", "berry"):
        assert [r["id"] for r in check(sample, "--find", term)["results"]] == [5]
    for option in (["--format", "json"], ["--format=json"]):
        out = StringIO()
        with patch.object(cli, "lookup", return_value=d), redirect_stdout(out):
            assert cli.main(option) == 0
        assert json.loads(out.getvalue()) == d
    for spelling in ("Rosebery", "roseberry"):
        d = check(sample, "--find", spelling)
        assert [r["id"] for r in d["results"]] == [5, 23]
        assert d["results"][1]["prohibited_areas"] is None
    d = check(sample, "--bbox", "151.20,-33.92,151.21,-33.91", "--format", "geojson")
    assert len(d["features"]) == 1
    assert d["features"][0]["geometry"]["coordinates"] == [151.2050752040987, -33.91303418288748]
    for args in (["--find", "Perth"], ["--find", " "], ["--bbox", "1,3,2,2"], ["--bbox", "0,0,1,1"]):
        assert check(sample, *args)["error"]["code"] == 2
    for field in ("OffLeashDescription", "ProhibitedAreas", "OffLeashTime"):
        bad = deepcopy(sample)
        del bad["features"][0]["attributes"][field]
        d = check(bad)
        assert d["meta"]["partial"] and d["meta"]["skipped"][0]["id"] == 1 and len(d["results"]) == 2
    bad = deepcopy(sample)
    bad["features"][2] = bad["features"][0]
    assert check(bad)["meta"]["skipped_count"] == 2
    for bad in (dict(sample, exceededTransferLimit=True), dict(sample, features=[]),
                dict(sample, spatialReference={"wkid": 3857}), {}):
        assert check(bad)["error"]["code"] == 6
    assert check(sample, total=4)["error"]["code"] == 6
    assert check(sample, stamp=9999999999999)["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.RateLimited("429", retry_after="25"), 4),
                      (cli.nzfetch.FetchError("unavailable"), 5)):
        with patch.object(cli.nzfetch, "fetch_json", side_effect=exc):
            assert cli.lookup([])["error"]["code"] == code


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
