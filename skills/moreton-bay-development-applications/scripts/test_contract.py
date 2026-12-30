#!/usr/bin/env python3
"""Check council map bounds, dates, paging and error handling offline."""
from copy import deepcopy
from datetime import datetime, timezone
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
EMPTY = json.loads((ROOT / "tests/fixtures/empty-count.json").read_text())
EMPTY_BOX = "153.15,-27.25,153.151,-27.249"
BOX = "153.09,-27.25,153.12,-27.21"


def run(*args, page=None, count=3, code=0, responses=None, now=None, redirect=None, box=BOX, queries=None):
    if responses is None:
        responses = [DATA["layer"], {"count": count}, page or DATA["page"]]
    replies = iter(responses)

    def fetch(url, **options):
        if queries is not None and "/query?" in url:
            queries.append(parse_qs(urlsplit(url).query))
        response = next(replies)
        if isinstance(response, Exception):
            raise response
        final = redirect(url) if redirect else url
        return json.dumps(response).encode(), "application/json", final

    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        clock.now.return_value = now or datetime(2026, 12, 23, tzinfo=timezone.utc)
        bounds = ["--bbox", box] if box else []
        assert cli.main([*bounds, "--limit", "2", *args, "--json"]) == code, out.getvalue()
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    first = run()
    assert first["meta"]["next_offset"] == 2 and not first["meta"]["paging_complete"]
    assert first["results"][0]["DECISION_DATE"] is None
    assert first["results"][0]["DECISION_TYPE_CODE"] is None
    assert [first["results"][0][k] for k in ("SA1_MAIN16", "SA2_MAIN16", "SA3_CODE16")] == [
        "31305137924", "313051379", "31305"]
    assert first["results"][1]["LODGED_DATE"] == "2026-12-02T08:50:44+10:00"
    geo = run("--format", "geojson")
    assert geo["type"] == "FeatureCollection"
    assert geo["features"][0]["geometry"]["coordinates"] == first["results"][0]["coordinates"]
    last = deepcopy(DATA["page"])
    last.pop("properties")
    last["features"].pop(0)
    final = run("--offset", "2", page=last)
    assert final["meta"]["paging_complete"] and final["meta"]["next_offset"] is None


def filters():
    page = deepcopy(DATA["page"])
    page.pop("properties")
    page["features"].pop()
    attrs = page["features"][0]["properties"]
    attrs.update(DECISION_TYPE_CODE="REFUSED", DECISION_TYPE_DESCRIPTION="Refused")
    for text, number in (("‘dā–2026–7’", "DA/2026/0007"),
                         ("DA/21612/2009/GEN/3", "DA/21612/2009/GEN/3"),
                         ("da 37251—2018 / v4chg / 2", "DA/37251/2018/V4CHG/2")):
        attrs["FORMATTED_APPLICATION_NUMBER"] = number
        queries = []
        result = run("--application", text, "--format", "geojson", box=None,
                     count=1, page=page, queries=queries)
        assert len(queries) == 2 and result["meta"]["bbox"] is None
        assert result["meta"]["filters"] == {"FORMATTED_APPLICATION_NUMBER": number}
        assert result["features"][0]["properties"]["DECISION_TYPE_CODE"] == "REFUSED"
        for params in queries:
            assert params["where"] == [f"FORMATTED_APPLICATION_NUMBER = '{number}'"]
            assert "geometry" not in params
    queries = []
    number = "DA/37251/2018/V4CHG/2"
    attrs["FORMATTED_APPLICATION_NUMBER"] = number
    result = run("--application", number, "--decision", "“rēfused”", count=1, page=page, queries=queries)
    assert result["results"][0]["DECISION_TYPE_CODE"] == "REFUSED"
    assert len(queries) == 2
    for params in queries:
        assert params["where"] == [f"FORMATTED_APPLICATION_NUMBER = '{number}' AND DECISION_TYPE_CODE = 'REFUSED'"]
        assert params["geometry"] == [BOX]
    empty = run("--decision", "approved", count=0)
    assert "match these filters" in empty["meta"]["warning"] and not empty["results"]
    assert empty["meta"]["filters"] == {"DECISION_TYPE_CODE": "APPROVED"}
    for args in (["--application", "DA/2026/7 OR 1=1"], ["--decision", "‘’"], ["--decision", "A' OR 1=1"]):
        assert "Supply" in run(*args, code=2, responses=[])["error"]["message"]
    for args in (["--application", "DA/2026/7"], ["--decision", "approved"]):
        assert "filters" in run(*args, code=6, page=page, count=1)["error"]["message"]
    with patch.object(cli, "request", side_effect=[DATA["layer"], EMPTY]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--application", "DA/2026/7"]) == 0
    assert "DA/2026/0007" in out.getvalue() and "match these filters" in out.getvalue()


def partial_pages():
    for mutate in (lambda f: f.pop("geometry"), lambda f: f["properties"].pop("LODGED_DATE"),
                   lambda f: f.update(id=float(f["id"])),
                   lambda f: f["geometry"].update(coordinates=[-27, 153]),
                   lambda f: f["properties"].update(DA_TRACKER_URL="bad"),
                   lambda f: f["properties"].update(DECISION_DATE=10**30)):
        bad = deepcopy(DATA["page"])
        mutate(bad["features"][0])
        result = run(page=bad)
        m = result["meta"]
        assert [x["OBJECTID"] for x in result["results"]] == [17103]
        assert (m["total"], m["returned"], m["skipped"], m["next_offset"]) == (3, 1, 1, 2)
        assert "Skipped 1" in m["warning"] and "DA/2026/6130" in m["skipped_records"][0]
        assert "OBJECTID 17107" in m["warning"]
    bad = deepcopy(DATA["page"])
    bad["features"][1] = None
    geo = run("--format", "geojson", page=bad)
    assert len(geo["features"]) == 1 and "row 2" in geo["meta"]["warning"]
    bad["features"][1] = bad["features"][0]
    assert "Duplicate" in run(page=bad)["meta"]["warning"]
    bad["features"] = [None, {}]
    assert "Skipped 2" in run(page=bad, code=6)["error"]["message"]


def original_page():
    page = deepcopy(DATA["page"])
    added = ("DECISION_TYPE_CODE", "SA1_MAIN16", "SA2_MAIN16", "SA3_CODE16")
    for feature in page["features"]:
        for field in added:
            del feature["properties"][field]
    result = run(page=page)
    assert result["meta"]["skipped"] == 0 and result["meta"]["next_offset"] == 2
    assert "SA2_MAIN16" in result["meta"]["warning"]
    expected = [dict(row, **dict.fromkeys(added)) for row in run()["results"]]
    assert result["results"] == expected
    run("--decision", "refused", page=page, code=6)
    layer = deepcopy(DATA["layer"])
    del layer["name"], layer["geometryType"]
    legacy = run(responses=[layer, {"count": 3}, page])
    assert legacy["results"] == expected and "metadata" in legacy["meta"]["warning"]
    run(responses=[layer, EMPTY], code=6)


def hostile():
    for flags in (["--json"], []):
        args = ["--bbox", EMPTY_BOX] + flags
        with patch.object(cli, "request", side_effect=[DATA["layer"], EMPTY]), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No applications mapped" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    for bad in ({}, {"count": False}, {"count": 0, "message": "maintenance"}, {"count": 0, "exceededTransferLimit": True}):
        run(responses=[DATA["layer"], bad], code=6)
    for transform in (lambda url: url.split("&geometry=")[0],
                      lambda url: url.replace("/query?", "/?"),
                      lambda url: url.replace("153.09", "153.08")):
        run(responses=[DATA["layer"], EMPTY], redirect=transform, code=6)
    run("--offset", "1", responses=[DATA["layer"], {"count": 3}, DATA["page"]],
        redirect=lambda url: url.replace("resultOffset=1", "resultOffset=0"), code=6)
    verified = run("--bbox", EMPTY_BOX, responses=[DATA["layer"], EMPTY],
                   redirect=lambda url: url.replace("?", "/?").replace("%2C", ","))
    assert verified["results"] == [] and verified["meta"]["paging_complete"]
    for change in (lambda url: url.replace("REFUSED", "APPROVED"),
                   lambda url: url.replace("https:", "http:"),
                   lambda url: url.replace("services-ap1.", "other."),
                   lambda url: url + "&where=1%3D1"):
        run("--decision", "refused", count=0, redirect=change, code=6)
    for changed in ({"name": "Other"}, {"geometryType": "esriGeometryPolygon"}):
        run(responses=[dict(DATA["layer"], **changed), EMPTY], code=6)
    run("--offset", "1", count=0, code=2)
    run("--offset", "3", code=2)
    run("--limit", "101", code=2, responses=[])
    run(count=2, code=6)
    for box in ("nan,0,1,1", "1,2,1,3", "100,-28,181,-25", "0,0,1,2"):
        run("--bbox", box, code=6 if box == "0,0,1,2" else 2)
    bad = deepcopy(DATA["page"])
    bad["features"].pop()
    run(page=bad, code=6)
    run(responses=[{"error": {"code": 500}}], code=5)
    run("--application", "DA/2026/7", box=None, code=5,
        responses=[DATA["layer"], {"count": 1}, cli.nzfetch.FetchError("timeout")])
    run(responses=[cli.nzfetch.Blocked("403")], code=4)
    error = run(code=4, responses=[cli.nzfetch.RateLimited("429", retry_after="45")])
    assert error["error"]["retry_after"] == "45"
    assert "over 14 days" in run(now=datetime(2027, 1, 15, tzinfo=timezone.utc))["meta"]["warning"]


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    filters()
    partial_pages()
    original_page()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
