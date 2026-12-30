#!/usr/bin/env python3
"""Test mapping, data integrity and source failures offline."""
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, fixtures
from contract_test import audit_skill


def checks():
    fixtures()
    layer = dict(serviceItemId=cli.ITEM, name="Waste Areas", geometryType="esriGeometryPolygon",
                 editingInfo={"dataLastEditDate": 1782090954647})
    ids = {"objectIdFieldName": "OBJECTID", "objectIds": [1, 6]}
    args = ["--point", "138.615", "-34.995"]
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "read_json") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T12:00:00+00:00")
        for bad in ([], ["--point", "nan", "-35"], ["--point", "1", "99"], ["--suburb", "Mitcham"]):
            assert cli.lookup(bad)["error"]["code"] == 2
        fetch.assert_not_called()
        fetch.side_effect = [layer, ids, SAMPLE]
        doc = cli.lookup(args)
        assert doc["results"][0]["domestic"] == "Tuesday" and not doc["meta"]["ambiguous"]
        assert doc["meta"]["total"] == 2 and not doc["meta"]["partial"]
        assert all("138.615" not in c.args[0] for c in fetch.call_args_list)
        fetch.side_effect = [layer, ids, SAMPLE]
        assert cli.lookup(["--point", "138.61", "-35"])["meta"]["ambiguous"]
        fetch.side_effect = [layer, ids, SAMPLE]
        assert cli.lookup(["--point", "138.5", "-35"])["error"]["code"] == 2
        damage = deepcopy(SAMPLE)
        damage["features"][0]["geometry"]["coordinates"][0].pop()
        damage["features"][1]["properties"]["GREEN_WAST"] = "unknown"
        fetch.side_effect = [layer, ids, damage]
        doc = cli.lookup(args)
        assert doc["meta"]["partial"] and doc["meta"]["skipped_ids"] == [1]
        assert doc["results"][0]["green_waste"] is None and doc["meta"]["unknown"]
        for bad in (dict(SAMPLE, next="pending"), dict(SAMPLE, exceededTransferLimit=True), dict(SAMPLE, crs={}),
                    dict(SAMPLE, features=SAMPLE["features"][:1]), {"error": {}}):
            fetch.side_effect = [layer, ids, bad]
            assert cli.lookup(args)["error"]["code"] == 6
        for year in (2024, 2029):
            clock.now.return_value = datetime.fromisoformat(f"{year}-03-01T00:00:00+00:00")
            fetch.side_effect = [layer, ids, SAMPLE]
            if year == 2024:
                assert cli.lookup(args)["error"]["code"] == 6
            else:
                assert "366 days" in cli.lookup(args)["meta"]["scope"]
        for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = exc
            assert cli.lookup(args)["error"]["code"] == code
    shape = deepcopy(SAMPLE["features"][1]["geometry"])
    shape["coordinates"].append([[138.612, -34.998], [138.618, -34.998], [138.615, -34.991], [138.612, -34.998]])
    assert cli.relation(shape, 138.615, -34.995) == "outside"


def check_empty_results():
    import io
    from contextlib import redirect_stdout
    layer = dict(serviceItemId=cli.ITEM, name="Waste Areas", geometryType="esriGeometryPolygon",
                 editingInfo={"dataLastEditDate": 1782090954647})
    folder = Path(__file__).parents[1] / "tests/fixtures"
    ids = json.loads((folder / "empty-ids.json").read_text())
    page = json.loads((folder / "empty.geojson").read_text())
    args = ["--point", "138.615", "-34.995"]

    def reply(url, **kwargs):
        path, query = url.split("?")
        final = path + "/?" + "&".join(reversed(query.split("&")))
        return json.dumps(next(parts)).encode(), "application/json", final.replace("%3D", "=")

    for flags in (["--json"], []):
        parts = iter([layer, ids, page])
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply), redirect_stdout(io.StringIO()) as out:
            assert cli.main([*args, *flags]) == 0
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No collection areas listed" in out.getvalue()

    for bad_ids, bad_page in (({"objectIds": []}, page), (ids, dict(page, crs={})),
                              (ids, dict(page, next="pending")), (ids, SAMPLE)):
        with patch.object(cli, "read_json", side_effect=[layer, bad_ids, bad_page]):
            assert cli.lookup(args)["error"]["code"] == 6

    for key in ("returnIdsOnly", "outFields"):
        def redirected(url, **kwargs):
            body, content_type, final = reply(url)
            return body, content_type, final.replace("where=1=1&", "") if key in url else final

        parts = iter([layer, ids, page])
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=redirected):
            assert cli.lookup(args)["error"]["code"] == 6


def check_map_details():
    import io
    from contextlib import redirect_stdout

    layer = dict(serviceItemId=cli.ITEM, name="Waste Areas", geometryType="esriGeometryPolygon",
                 editingInfo={"dataLastEditDate": 1782090954647})
    ids = {"objectIdFieldName": "OBJECTID", "objectIds": [1, 6]}
    args = ["--point", "138.615", "-34.995"]
    page = deepcopy(SAMPLE)
    link = "https://www.mitchamcouncil.sa.gov.au/our-services/bins,-waste-and-recycling/hard-waste-collection"
    props = page["features"][1]["properties"]
    props.update(COMMERICAL="Not Applicable", HARD_RUBBI="Example arrangement", HARD_RUBBISH_LINK=link)
    with patch.object(cli, "read_json") as fetch:
        fetch.side_effect = [layer, ids, page]
        row = cli.lookup(args)["results"][0]
        assert row["hard_rubbish"] == "Example arrangement" and row["hard_rubbish_link"] == link
        assert row["commercial_waste"] == "Not Applicable"
        query = dict(cli.parse_qsl(cli.urlsplit(fetch.call_args.args[0]).query))
        assert {"HARD_RUBBISH_LINK", "HARD_RUBBI", "COMMERICAL"} <= set(query["outFields"].split(","))
        bad_identity = deepcopy(page["features"][0])
        bad_identity["properties"]["OBJECTID"] = True
        for bad in (None, {}, {"id": []}, {"id": True}, bad_identity):
            page["features"][0] = bad
            fetch.side_effect = [layer, ids, page]
            doc = cli.lookup(args)
            assert doc["results"][0]["object_id"] == 6 and doc["meta"]["partial"]
            assert doc["meta"]["skipped_ids"] == [1] and doc["meta"]["skipped_count"] == 1
        fetch.side_effect = [layer, ids, page]
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0
        assert all(t in out.getvalue() for t in (link, "Example arrangement", "Not Applicable", "Skipped 1", "[1]"))
        # A missing GeoJSON id must not hide a duplicate or foreign OBJECTID.
        for ident in (1, 6, 9):
            feature = deepcopy(SAMPLE["features"][0])
            del feature["id"]
            feature["properties"]["OBJECTID"] = ident
            page["features"][0] = feature
            fetch.side_effect = [layer, ids, page]
            doc = cli.lookup(args)
            if ident == 1:
                assert doc["meta"]["skipped_ids"] == [1] and doc["results"][0]["object_id"] == 6
            else:
                assert doc.get("error", {}).get("code") == 6 and not doc["results"]
        for ident in (6, 9, 6.0, 9.5):
            page["features"][0] = dict(id=1, properties={"OBJECTID": ident})
            fetch.side_effect = [layer, ids, page]
            assert cli.lookup(args).get("error", {}).get("code") == 6
            page["features"][0] = {"id": ident}
            fetch.side_effect = [layer, ids, page]
            assert cli.lookup(args)["error"]["code"] == 6
        page["features"][0] = None
        fetch.side_effect = [layer, ids, page]
        missing = cli.lookup(["--point", "138.605", "-34.995"])
        assert missing["error"]["code"] == 6 and missing["meta"]["skipped_ids"] == [1]
        props.update(HARD_RUBBISH_LINK="https://invalid.example/path", HARD_RUBBI={}, COMMERICAL=" ")
        fetch.side_effect = [layer, ids, page]
        doc = cli.lookup(args)
        assert doc["results"][0]["domestic"] == "Tuesday"
        for key in ("hard_rubbish_link", "hard_rubbish", "commercial_waste"):
            assert doc["results"][0][key] is None and f"area 6 {key}" in doc["meta"]["unknown"]


if __name__ == "__main__":
    for status, expected in ((429, 4), (403, 4), (503, 5)):
        error = {"error": {"code": status}}
        with patch.object(cli, "read_json", return_value=error):
            assert cli.lookup(["--point", "138.615", "-34.995"])["error"]["code"] == expected
    check_map_details()
    check_empty_results()
    assert not cli.age_warning(366)
    assert "The collection map is over 366 days old" in cli.age_warning(367)
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    report["checks"].append("local_collection_zones")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
