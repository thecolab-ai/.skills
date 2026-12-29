#!/usr/bin/env python3
"""Offline command and source contracts."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty():
    totals, page = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    replies = [{"editingInfo": {"dataLastEditDate": 1000000000000}}, totals, page]
    for bad in ({"features": [], "error": {}}, dict(page, count=1), dict(page, next="page2"), dict(page, exceededTransferLimit=True)):
        with patch.object(cli, "fetch_json", side_effect=[*replies[:2], bad]):
            assert smoke_test.run("--point", "145.0,-38.0")[0] == 6
    with patch.object(cli, "fetch_json", side_effect=[*replies[:2], {"features": []}]):
        assert smoke_test.run("--zone", "4")[0] == 0
    for flags in ([], ["--json"]):
        with patch.object(cli, "fetch_json", side_effect=replies), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--point", "145.0,-38.0", *flags]) == 0, out.getvalue()
        assert "None listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


def check_redirects():
    path = cli.URL + "/query"
    query = "geometry=145.0%2C-38.0&returnCountOnly=true&f=json"
    url = path + "?" + query
    canonical = path + "/?" + "&".join(reversed(query.split("&"))).replace("+", "%20")
    dropped = path + "?" + query.partition("&")[2]
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())[0]
    body = json.dumps(empty).encode()
    for marker in ({"next": None}, {"nextPage": "page2"}, {"resultPaginationToken": "page2"}):
        paged = json.dumps(dict(empty, **marker)).encode()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(paged, "application/json", url)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_json(url)
    for final in (canonical, dropped, url.replace(path, path.rsplit("/", 1)[0]), url + "&offset=1"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", final)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_json(url)


def check_schedules(sample):
    info = {"editingInfo": {"dataLastEditDate": 1000000000000}}
    a, b = sample["features"]
    label = deepcopy(b)
    label["attributes"].update(CollectionDay_Recycling="Tuesday – Green Zone", GreenWaste_Frequency=None)
    replies = [info, {"count": 1}, {"features": [label]}]
    with patch.object(cli, "fetch_json", side_effect=replies) as fetch:
        code, result = smoke_test.run("--zone", "“Zōne–04”")
        assert code == 0
        row, = result["results"]
        assert row["zone"] == "4" and row["recycling"] == "Tuesday – Green Zone"
        assert row["garbage_frequency_days"] == 7 and row["recycling_frequency_days"] == 14
        assert row["green_waste_frequency_days"] is None
        url = fetch.call_args.args[0]
        assert "CollectionZone_Ref%3D%274%27" in url and all(k in url for k in cli.FREQUENCIES.values())
    with patch.object(cli, "fetch_json", side_effect=replies), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--zone", "04"]) == 0
        assert "every 7 days" in out.getvalue() and "frequency unknown" in out.getvalue()
    del label["attributes"]["GreenWaste_Frequency"]
    with patch.object(cli, "fetch_json", side_effect=replies):
        assert smoke_test.run("--zone", "4")[1]["results"][0]["green_waste_frequency_days"] is None
    with patch.object(cli, "fetch_json", return_value={}) as fetch:
        for zone in ("-4", "zone 11", "1–2", "zone", "“−4”", "‘-04’", "Zone -4", "Zone −4", "1’0"):
            assert smoke_test.run("--zone", zone)[0] == 2, zone
        fetch.assert_not_called()
    with patch.object(cli, "fetch_json", side_effect=[info, {"count": 2}, sample]):
        rows = smoke_test.run("--point", "144.9,-37.8")[1]["results"]
        assert [r["green_waste_frequency_days"] for r in rows] == [14, 14]
    for changes in ({"CollectionDay_Recycling": "unknown"}, {"Recycle_Frequency": False}):
        bad = {"attributes": dict(b["attributes"], **changes)}
        with patch.object(cli, "fetch_json", side_effect=[info, {"count": 2}, {"features": [a, bad]}]):
            code, result = smoke_test.run("--point", "144.9,-37.8")
            meta = result["meta"]
            assert code == 0 and result["results"][0]["zone"] == "9"
            assert meta["total_count"] == 2 and meta["returned"] == meta["skipped_count"] == 1
            assert meta["ambiguous"] and meta["skipped"] == ["zone 4 (OBJECTID 6)"]
            assert "zone 4" in meta["warning"]
        with patch.object(cli, "fetch_json", side_effect=[info, {"count": 1}, {"features": [bad]}]):
            assert smoke_test.run("--zone", "4")[0] == 6
    with patch.object(cli, "fetch_json", side_effect=[info, {"count": 2}, {"features": [a, {}]}]):
        code, result = smoke_test.run("--point", "144.9,-37.8")
        assert code == 0 and result["meta"]["skipped"] == ["row 2"]
    with patch.object(cli, "fetch_json", side_effect=[info, {"count": 2}, dict(sample, count=1)]):
        assert smoke_test.run("--point", "144.9,-37.8")[0] == 6


if __name__ == "__main__":
    for status, expected in ((429, 4), (403, 4), (503, 5)):
        error = {"error": {"code": status}}
        with patch.object(cli, "fetch_json", return_value=error):
            assert smoke_test.run("--point", "144.9,-37.8")[0] == expected
    check_redirects()
    check_empty()
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    check_schedules(sample)
    with patch.object(cli, "fetch_json", side_effect=[
            {"editingInfo": {"dataLastEditDate": 1000000000000}}, {"count": 2}, sample]):
        assert "366 days" in smoke_test.run("--point", "144.9,-37.8")[1]["meta"]["warning"]
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        smoke_test.fixtures()
        result["checks"].append("maribyrnong_bin_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
