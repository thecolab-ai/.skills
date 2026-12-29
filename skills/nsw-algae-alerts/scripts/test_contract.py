#!/usr/bin/env python3
"""Check WaterNSW public samples and legend. © State of New South Wales through WaterNSW."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
REPORT = json.loads((ROOT / "tests/fixtures/sites.json").read_text())
NOW = datetime(2026, 12, 23, 11, 47, tzinfo=timezone.utc)
IDS = {"objectIds": [2, 222, 223, 1162]}
LAYER = {
    "dateFieldsTimeReference": {"timeZone": "UTC"},
    "maxRecordCount": 2000,
    "drawingInfo": {"renderer": {"field1": "current_status", "uniqueValueInfos": [
        {"value": "0", "label": "Green"}, {"value": "1", "label": "Amber"}, {"value": "2", "label": "Red"}
    ]}},
}


def invoke(code, *args, report=REPORT, ids=IDS, layer=LAYER, failure=None, redirect=lambda url: url):
    out = io.StringIO()
    replies = iter([layer, ids, report])

    def fetch(url, **kwargs):
        return json.dumps(next(replies)).encode(), "application/json", redirect(url)

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure or fetch), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = NOW
        assert cli.main(["--json", "--site", "hume", *args]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.DATA
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def change(before, after):
    return json.loads(json.dumps(REPORT).replace(before, after))


def check_fixture():
    data = invoke(0)
    assert data["meta"]["map_sites"] == 4 and data["meta"]["paging_complete"]
    assert data["meta"]["latest_data"] == "2026-12-21T10:35:00+11:00"
    heywoods, resort = data["results"]
    assert heywoods["map_label"] == "Red" and resort["cyanobacteria_cells_per_ml"] == 206509
    assert invoke(0, "--site", "n57")["results"][0]["map_label"] == "Green"
    old = invoke(0, "--site", "sunset strip")["results"][0]
    assert old["older_than_14_days"] and old["region"] is None and old["potentially_toxic_cells_per_ml"] == 0
    assert invoke(0, report=change("656176.0", "null"))["results"][0]["potentially_toxic_cells_per_ml"] is None


def check_sites():
    assert "dom_tox,useage,lat,long" in cli.DATA
    report = json.loads(json.dumps(REPORT))
    report["features"][0]["attributes"].update(dom_tox="Example sp.", useage="Recreation",
                                                lat=-33.75, long=150.6)
    sample, = invoke(0, "--site", "“n57”", report=report)["results"]
    assert sample["dominant_toxic_species"] == "Example sp." and sample["usage"] == "Recreation"
    assert (sample["latitude"], sample["longitude"]) == (-33.75, 150.6)
    site, = invoke(0, "--site", "Nepēan River at Penrith")["results"]
    assert site["code"] == "N57" and site["dominant_toxic_species"] is None
    for query in ("at Penrīth", "Nepean River at"):
        assert invoke(0, "--site", query)["results"] == [site]
    assert len(invoke(0, "--site", "Lāke–Hume")["results"]) == 2
    for key, bad, field in (("lat", 91, "latitude"), ("long", -181, "longitude"),
                            ("dom_tox", [], "dominant_toxic_species"), ("useage", 1, "usage")):
        malformed = change('"OBJECTID": 222', f'"OBJECTID": 222, "{key}": {bad}')
        result = invoke(0, "--site", "DLH001", report=malformed)
        assert result["results"][0][field] is None
        assert result["results"][0]["potentially_toxic_cells_per_ml"] == 656176
        assert result["meta"]["skipped_count"] == 0
        warning, = result["meta"]["field_warnings"]
        assert "DLH001" in warning and field in warning
    with patch.object(cli, "lookup", return_value=result), redirect_stdout(io.StringIO()), \
            redirect_stderr(io.StringIO()) as err:
        assert cli.main(["--site", "DLH001"]) == 0
    assert warning in err.getvalue()
    for broken in (change("1797809700000", "1897809700000"), change("656176.0", "-1"),
                   change('"Lake Hume at Heywoods"', 'null')):
        partial = invoke(0, report=broken)
        assert [r["code"] for r in partial["results"]] == ["DLH002"]
        assert partial["meta"]["skipped_count"] == 1 and "DLH001" in partial["meta"]["skipped"][0]
        assert invoke(6, "--site", "DLH001", report=broken)["meta"]["skipped_count"] == 1
    duplicate = invoke(0, "--site", "N57", report=change("DLH001", "DLH002"))
    assert duplicate["meta"]["skipped_count"] == 2
    with patch.object(cli, "lookup", return_value=duplicate), redirect_stdout(io.StringIO()) as out, \
            redirect_stderr(io.StringIO()) as err:
        assert cli.main(["--site", "N57"]) == 0
    assert "Skipped 2" in err.getvalue() and "DLH002" in err.getvalue()
    assert "Dominant toxic species" in out.getvalue() and "Latitude / longitude" in out.getvalue()


def errors():
    invoke(2, "--site", "unknown")
    invoke(2, "--page", "2")
    invoke(6, report=dict(REPORT, next="page2"))
    invoke(6, ids={"objectIds": []})
    ids = json.loads((ROOT / "tests/fixtures/empty-ids.json").read_text())
    sites = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    empty = invoke(0, ids=ids, report=sites, redirect=lambda url: url.replace("1%3D1", "1=1"))
    invoke(6, ids=ids, report=REPORT)
    invoke(6, ids=ids, report={"features": []})
    invoke(6, ids=ids, report=dict(sites, message="Maintenance"))
    invoke(6, ids=dict(ids, objectIds=[]), report=sites)
    invoke(6, ids=ids, report=sites, redirect=lambda url: url.replace("where=1%3D1&", ""))
    invoke(6, ids=ids, report=sites, redirect=lambda url: cli.URL if url == cli.DATA else url)
    invoke(6, redirect=lambda url: url.replace("/query?", "/query/?"))

    assert empty["results"] == [] and "No sites listed" in empty["meta"]["notice"]
    invoke(6, ids={"objectIds": [2, 222, 223]})
    invoke(6, layer=json.loads(json.dumps(LAYER).replace("Green", "Blue")))
    conflicting = json.loads(json.dumps(LAYER))
    conflicting["drawingInfo"]["renderer"]["uniqueValueInfos"].insert(0, {"value": "0", "label": "Red"})
    invoke(6, layer=conflicting)
    invoke(6, ids=dict(IDS, objectIdFieldName="Other"))
    invoke(6, report=dict(REPORT, objectIdFieldName="Other"))
    invoke(6, ids={"objectIds": [None, 222, 223, 1162]}, report=change('"OBJECTID": 2,', '"OBJECTID": null,'))
    invoke(6, report=change('"OBJECTID": 2,', '"OBJECTID": 2.0,'))
    for broken in ({"features": []}, dict(REPORT, exceededTransferLimit=True), {"error": {}},
                   change("current_status", "old"), change("DLH001", "DLH002")):
        invoke(6, report=broken)
    invoke(4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    for status, expected in ((429, 4), (403, 4), (503, 5)):
        error = {"error": {"code": status}}
        invoke(expected, layer=error)
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixture()
    check_sites()
    errors()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
