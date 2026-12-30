#!/usr/bin/env python3
"""Offline coverage, freshness, time conversion and failure checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import DATA, NOW, SAMPLE, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, layer=SAMPLE["layer"], ids=SAMPLE["ids"], data=DATA, expected=0):
    with patch.object(cli, "datetime", Clock), patch.object(cli.time, "sleep"), patch.object(
            cli, "fetch_json", side_effect=[layer, ids, data]
    ), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    result = json.loads(out.getvalue())
    assert code == expected, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert result["error"]["code"] == expected and not result["results"]
    return result


def changed(**attrs):
    first, second = DATA["features"]
    return {**DATA, "features": [{"attributes": {**first["attributes"], **attrs}}, second]}


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    ids, points = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    empty = invoke(ids=ids, data=points)
    assert invoke(ids=ids, data=dict(DATA, features=[]))["results"] == []
    full = dict(points, fields=DATA["fields"], geometryType="esriGeometryPoint",
                spatialReference={"wkid": 102100, "latestWkid": 3857})
    assert invoke(ids=ids, data=full)["results"] == []
    malformed = dict(points, uniqueIdField=dict(points["uniqueIdField"], isSystemMaintained=1))
    invoke(ids=ids, data=malformed, expected=6)
    invoke(ids=dict(ids, objectIds=None), data=points, expected=6)
    invoke(ids=ids, data={"objectIdFieldName": "OBJECTID", "features": []}, expected=6)
    assert empty["results"] == [] and "No mapped outages listed" in empty["meta"]["notice"]
    invoke(ids=dict(SAMPLE["ids"], objectIds=[]), data=dict(DATA, features=[], fields=[]), expected=6)
    data = invoke("--suburb", "Bay")
    assert data["meta"]["paging_complete"] and data["meta"]["total_points"] == 2
    assert data["meta"]["points_without_suburb"] == 1 and data["meta"]["returned"] == 1
    assert data["meta"]["latest_data"] == "2026-12-23T12:00:00Z"
    assert invoke("--request", "100002")["results"][0]["category"] == "completed"
    blank = changed(request_id="100002", outage_status="WATER_ON", suburbs_impacted="  ",
                    streets_impacted="", proposed_streets_affected="")
    same = invoke("--request", "100002", data=blank)
    assert len(same["results"]) == 2 and same["meta"]["points_without_suburb"] == 2
    assert all(same["results"][0][key] is None for key in cli.STRINGS[2:])
    invoke("--category", "planned", data=blank, expected=2)
    street = invoke("--street", "Ēxample–Street", "--suburb", "Bay")
    assert street["meta"]["map_url"] == cli.MAP and "no_impacted_parcels" in cli.URL
    assert [(r["objectid"], r["no_impacted_parcels"]) for r in street["results"]] == [(101, 6)]
    proposed = changed(streets_impacted=None, proposed_streets_affected="North St, King Rd", no_impacted_parcels=0)
    assert invoke("--street", "King Road", data=proposed)["results"][0]["no_impacted_parcels"] == 0
    roads = changed(streets_impacted="Turton Rd, Christo Rd", proposed_streets_affected="KING STATION RD")
    invoke("--street", "Street", data=roads, expected=2)
    invoke("--street", "King Street", data=roads, expected=2)
    assert invoke("--street", "Street", data=proposed)["results"]
    assert invoke("--street", "Christo Road", data=roads)["results"]
    invoke("--street", "King Road", "--category", "completed", data=proposed, expected=2)
    invoke("--street", " ’ ", expected=2)
    with patch.object(cli, "datetime", Clock), patch.object(cli.time, "sleep"), patch.object(
            cli, "fetch_json", side_effect=[SAMPLE["layer"], SAMPLE["ids"], proposed]
    ), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--street", "King"]) == 0
    assert "Impacted parcels 0" in out.getvalue() and "point 101" in out.getvalue() and cli.MAP in out.getvalue()
    assert invoke("--category", "reported", data=changed(outage_status="RAISED"))["results"][0]["request_id"]
    active = changed(outage_status="WATER_OFF", actual_water_off=1798027200000, estimated_shutdown_duration=1.5)
    assert invoke("--category", "current", data=active)["results"][0]["estimated_shutdown_hours"] == 1.5
    old = invoke(data=changed(planned_water_off=1782900000000))["results"][0]
    assert old["planned_water_off"].endswith("+10:00") and old["time_note"]
    for args in (["--suburb", "unknown"], ["--category", "new"], ["--request", "123"], ["--request", " "]):
        invoke(*args, expected=2)
    for edits in ({"features": []}, {"features": DATA["features"][1:]}, {"fields": []},
                  {"error": {}}, {"exceededTransferLimit": True}):
        invoke(data={**DATA, **edits}, expected=6)
    invoke(data=changed(OBJECTID=102), expected=6)
    invoke(data=changed(OBJECTID=999), expected=6)
    invoke(data=changed(outage_status=None), expected=6)
    invoke(data=changed(OBJECTID=None, outage_status=None), expected=6)
    for changes in ({"OBJECTID": None}, {"proposed_streets_affected": 42}, {"request_id": " "},
                    {"no_impacted_parcels": -1}, {"actual_water_off": 1798063200000}, {"request_id": None},
                    {"outage_status": "NEW"}, {"planned_water_on": 1798027200000},
                    {"estimated_shutdown_duration": -1}, {"planned_water_off": "tomorrow"}):
        partial = invoke(data=changed(**changes))
        assert [r["objectid"] for r in partial["results"]] == [102]
        meta = partial["meta"]
        assert meta["partial"] and not meta["paging_complete"] and meta["total_points"] == 2
        assert meta["skipped_ids"] == [101] and "Skipped 1" in meta["notice"] and "101" in meta["warning"]
    failed = invoke("--suburb", "Bay", data=changed(request_id=None), expected=6)
    assert "101" in failed["error"]["message"]
    invoke(data=dict(DATA, features=[None, None]), expected=6)
    old = invoke(layer={**SAMPLE["layer"], "editingInfo": {"dataLastEditDate": 1798026000000}})
    assert "15 minutes old" in old["meta"]["notice"]
    invoke(layer={**SAMPLE["layer"], "editingInfo": {"dataLastEditDate": 1798030000000}}, expected=6)
    invoke(ids={**SAMPLE["ids"], "objectIds": []}, expected=6)
    invoke(ids=cli.nzfetch.Blocked("403"), expected=4)
    invoke(data=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(layer=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    replies = [SAMPLE["layer"], *json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())]
    for flags in ([], ["--json"]):
        with patch.object(cli.time, "sleep"), patch.object(cli, "fetch_json", side_effect=replies), redirect_stdout(io.StringIO()) as out:
            assert cli.main([*flags]) == 0, out.getvalue()
        assert "No mapped outages listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


def check_redirects():
    endpoint = cli.LAYER + "/query"
    search = "where=outage_status+IS+NOT+NULL"
    url = endpoint + "?f=json&" + search
    canonical = endpoint + "/?" + search.replace("+", "%20").replace("%2C", ",") + "&f=json"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', "application/json", canonical)):
        assert cli.fetch_json(url) == {}
    for final in (endpoint + "?f=json", url + "&" + search, url.replace("/query", "/other")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', "application/json", final)):
            try:
                cli.fetch_json(url)
            except ValueError as exc:
                assert "Redirect" in str(exc)
            else:
                raise AssertionError("Changed map query accepted")


if __name__ == "__main__":
    for status, expected in ((429, 4), (403, 4), (503, 5)):
        error = {"error": {"code": status}}
        invoke(layer=error, expected=expected)
    check_redirects()
    check_empty()
    main()
