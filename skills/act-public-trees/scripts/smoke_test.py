#!/usr/bin/env python3
"""Check ACT trees and one live page."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as output:
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    meta = {"editingInfo": {"dataLastEditDate": 1796598450733}}
    count = {"count": 2}
    query = ("--location", "hannon", "--suburb", "Kaleen", "--genus", "eucalyptus")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_json") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+00:00")
        for args in ((), ("--suburb", " "), (*query, "--offset", "-1"), ("--bbox", "2,3,1,1"),
                     ("--asset", "TREE%"), ("--location", "a;"), ("--location", "a_b"),
                     ("--location", "a%"), ("--genus", "_"), (*query, "--limit", "101")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        rural = dict(sample["features"][0], attributes=dict(sample["features"][0]["attributes"],
                     SUBURB="BELCONNEN (RURAL DISTRICT)", GENUS="X_Cupocyparis",
                     LOCATION="FEDERAL (N) / HORSE PARK & AMAROO, BLK 6"))
        fetch.side_effect = [meta, {"count": 1}, dict(sample, features=[rural])]
        code, result = run("--suburb", "Belconnen (Rural District)", "--genus", "X_Cupocyparis",
                           "--location", "Federal (N) / Horse Park & Amaroo, Blk 6")
        assert code == 0 and result["results"][0]["genus"] == "X_Cupocyparis"
        rural_where = parse_qs(urlsplit(fetch.call_args.args[0]).query)["where"][0]
        assert "SUBURB) = 'BELCONNEN (RURAL DISTRICT)'" in rural_where
        assert "GENUS) = 'X_CUPOCYPARIS'" in rural_where
        assert "LIKE '%FEDERAL (N) / HORSE PARK & AMAROO, BLK 6%'" in rural_where.replace("[ ‐‑‒–—―−-]", " ")
        fetch.side_effect = [meta, count, sample]
        code, result = run(*query, "--bbox", "149,-35.3,149.11,-35.2", "--format", "geojson")
        assert code == 0 and result["meta"]["total_count"] == 2
        feature = result["features"][0]
        assert feature["geometry"]["coordinates"] == [149.10658288711156, -35.23787361059672]
        assert feature["properties"]["botanical_name"] == "Eucalyptus polyanthemos subsp. polyanthemos"
        assert feature["properties"]["last_edited_date"] == "2022-10-20T22:35:15+00:00"
        params = [parse_qs(urlsplit(c.args[0]).query) for c in fetch.call_args_list[-2:]]
        assert params[0]["geometry"] == params[1]["geometry"] and params[0]["where"] == params[1]["where"]
        assert "LIKE '%HANNON%'" in params[0]["where"][0]
        fetch.side_effect = [meta, {"count": 0}, json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())]
        assert run("--suburb", "O'Connor")[0] == 0
        assert "O''CONNOR" in parse_qs(urlsplit(fetch.call_args.args[0]).query)["where"][0]
        fetch.side_effect = [meta, count]
        assert run(*query, "--offset", "2")[0] == 2
        first, second = sample["features"]
        fetch.side_effect = [meta, count, dict(sample, features=[first], exceededTransferLimit=True)]
        code, result = run(*query, "--limit", "1")
        assert code == 0 and result["meta"]["next_offset"] == 1 and not result["meta"]["paging_finished"]
        fetch.side_effect = [meta, count, dict(sample, features=[second])]
        code, result = run(*query, "--limit", "1", "--offset", "1")
        assert code == 0 and result["meta"]["paging_finished"] and result["meta"]["partial"]
        assert result["results"][0]["asset_id"] == "TREE78" and "resultOffset=1" in fetch.call_args.args[0]
        box = ("--bbox", "149.1066,-35.24,149.11,-35.2")
        fetch.side_effect = [meta, {"count": 3}, dict(sample, exceededTransferLimit=True)]
        code, result = run(*box, "--limit", "2", "--format", "geojson")
        assert code == 0 and result["features"][0]["properties"]["asset_id"] == "TREE78"
        m = result["meta"]
        assert m["returned"] == 1 and m["partial"] and m["next_offset"] == 2
        assert m["total_count"] == 3 and m["count_scope"] == "ArcGIS candidates"
        assert m["skipped_count"] == 1 and m["skipped"] == ["TREE46"]
        fetch.side_effect = [meta, count, dict(sample, features=[first], exceededTransferLimit=True)]
        code, result = run(*box, "--limit", "1")
        assert code == 2 and result["meta"]["next_offset"] == 1
        assert result["meta"]["skipped"] == ["TREE46"]
        for broken in (dict(first, attributes=dict(first["attributes"], LAST_EDITED_DATE=None)),
                       dict(first, attributes=dict(first["attributes"], ASSET_SUB_TYPE=None)),
                       dict(first, geometry=None)):
            fetch.side_effect = [meta, {"count": 3},
                                 dict(sample, features=[broken, second], exceededTransferLimit=True)]
            code, result = run(*query, "--limit", "2")
            assert code == 0 and [r["asset_id"] for r in result["results"]] == ["TREE78"]
            m = result["meta"]
            assert m["partial"] and m["skipped"] == ["TREE46"] and m["next_offset"] == 2
            assert m["skipped_count"] == 1 and m["skip_reasons"]["TREE46"]
            fetch.side_effect = [meta, {"count": 1}, dict(sample, features=[broken])]
            assert run(*query)[0] == 6
        unknown = dict(first, attributes=dict(first["attributes"], BOTANICAL_NAME=None, GENUS=None))
        fetch.side_effect = [meta, {"count": 1}, dict(sample, features=[unknown])]
        assert run("--asset", "tree46")[1]["results"][0]["botanical_name"] is None
        blanks = dict(OPERATIONAL_STATE=None, GENUS="", SPECIES=" ", NATIVE_OR_EXOTIC="",
                      BOTANICAL_NAME="  ", LOCATION="")
        sparse = dict(first, attributes=dict(first["attributes"], **blanks))
        fetch.side_effect = [meta, count, dict(sample, features=[sparse, second])]
        code, result = run("--suburb", "Kaleen")
        assert code == 0 and result["meta"]["returned"] == 2
        assert all(result["results"][0][k.lower()] is None for k in blanks)
        assert result["results"][1]["asset_id"] == "TREE78"
        with redirect_stdout(io.StringIO()) as display:
            cli.display(result["results"], result["meta"])
        assert "unknown | unknown | unknown" in display.getvalue()
        for value in (None, "", "  ", 42, "TREE\ufffd"):
            broken = dict(first, attributes=dict(first["attributes"], ASSET_ID=value))
            fetch.side_effect = [meta, {"count": 3},
                                 dict(sample, features=[broken, second], exceededTransferLimit=True)]
            code, result = run(*query, "--limit", "2")
            assert code == 0 and [r["asset_id"] for r in result["results"]] == ["TREE78"]
            m = result["meta"]
            assert m["partial"] and m["unreadable_records"] and m["next_offset"] == 2
            assert m["skipped"] == ["OBJECTID 841491"] and m["skipped_count"] == 1
            assert m["skip_reasons"]["OBJECTID 841491"] == "invalid ASSET_ID"
        missing = dict(first, attributes={k: v for k, v in first["attributes"].items() if k != "ASSET_ID"})
        fetch.side_effect = [meta, count, dict(sample, features=[missing, second])]
        assert run(*query)[1]["meta"]["skipped"] == ["OBJECTID 841491"]
        duplicate = dict(first, attributes=dict(first["attributes"], ASSET_ID="TREE78"))
        for bad in (dict(sample, features=[duplicate, second]),
                    dict(sample, exceededTransferLimit=True), dict(sample, features=[first]),
                    dict(sample, features=[first, first]), dict(sample, features=[dict(second, attributes={}), {}]),
                    dict(sample, features=[second, first]), dict(sample, features=[unknown, second]),
                    dict(sample, spatialReference={"wkid": 3857}), {"error": {}}):
            fetch.side_effect = [meta, count, bad]
            assert run(*query)[0] == 6
        clock.now.return_value = datetime.fromisoformat("2028-12-23T09:00:00+00:00")
        fetch.side_effect = [meta, count, sample]
        assert "Stale" in run(*query)[1]["meta"]["warning"]
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = error
            assert run(*query)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"


def main():
    fixtures()
    print("[PASS] fixture genus, location, map points, dates and transfer limits")
    code, result = run("--suburb", "Banks", "--limit", "1")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0 and result["results"][0]["suburb"] == "BANKS"
    print("[PASS] live ACT tree point and suburb")


if __name__ == "__main__":
    main()
