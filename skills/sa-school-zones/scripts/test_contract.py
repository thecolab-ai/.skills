#!/usr/bin/env python3
"""Offline layer selection, overlap, completeness and failure checks."""
from copy import deepcopy
from datetime import datetime
from unittest.mock import patch

import cli
from smoke_test import ARGS, DATA, LAYER, ROOT, check, fixture
from contract_test import assert_empty_text, run_contract_test


def tests():
    check()
    for args in ([], ARGS[:-1], ARGS + ["--level", "6"], ARGS + ["--year", "2029"],
                 ARGS + ["--lon", "nan"], ARGS + ["--lat", "-45"]):
        assert fixture(args)["error"]["code"] == 2
    assert fixture(year=2028)["error"]["code"] == 2
    for layers in ([], [LAYER, LAYER], [dict(LAYER, name="HighSchoolZones2027EY8")],
                   [dict(LAYER, geometryType="esriGeometryPoint")]):
        assert fixture(layers=layers)["error"]["code"] == 6
    for data in ([], {}, dict(DATA, exceededTransferLimit=True), dict(DATA, features=DATA["features"][:1]),
                 dict(DATA, fields=DATA["fields"][:-1]), dict(DATA, features=[None, {}])):
        assert fixture(data=data)["error"]["code"] == 6
    assert fixture(count=None)["error"]["code"] == 6
    empty = fixture(data=dict(DATA, features=[]), count=0)
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    assert "error" not in empty and "Local school unknown" in empty["meta"]["notice"]
    with patch.object(cli, "lookup", return_value=empty):
        assert_empty_text(cli.main, [], "Local school unknown")
    for bad in (None, {}, {"school": " "}, {"org_num": []}, {"schoolzone": "N"}, {"is_visible_fas": 0}):
        data = deepcopy(DATA)
        if bad:
            data["features"][0]["attributes"].update(bad)
        else:
            data["features"][0] = bad
        result = fixture(data=data)
        assert result["meta"]["partial"] and result["meta"]["skipped"][0]["row"] == 1
        assert [r["org_num"] for r in result["results"]] == [1919]
    duplicate = dict(DATA, features=DATA["features"] + DATA["features"][:1])
    assert fixture(data=duplicate, count=3)["meta"]["skipped_count"] == 2
    for level, name in (("primary", "PrimarySchoolZones2027EY"), ("preschool", "PreschoolCatchments2027EY")):
        row = dict(DATA["features"][0]["attributes"])
        del row["schoolzone"]
        if level == "preschool":
            row.update(name=row.pop("school"), catchment_name="Example area")
        data = dict(DATA, features=[{"attributes": row}], fields=[{"name": k} for k in row])
        result = fixture(ARGS + ["--level", level], data, 1, [dict(LAYER, name=name)])
        assert result["results"][0]["org_num"] == 768 and result["meta"]["layer"] == name
        if level == "preschool":
            assert result["results"][0]["catchment"] == "Example area"
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.UnexpectedReply("bad data"), 6)]:
        with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
                cli.nzfetch, "fetch_json", side_effect=exc):
            clock.now.return_value = datetime(2026, 12, 23)
            result = cli.lookup(ARGS)
        assert result["error"]["code"] == code and result["results"] == []
        if exc.retry_after:
            assert result["error"]["retry_after"] == "20"


if __name__ == "__main__":
    tests()
    print("[PASS] layer selection, overlaps, partial rows and failures")
    raise SystemExit(run_contract_test(ROOT))
