#!/usr/bin/env python3
"""Exercise missing labels, mismatched pages, geometry and service failures."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE

OLD = {"serviceItemId": cli.ITEM, "editingInfo": {"dataLastEditDate": 1600000000000}}
IDS = {"objectIds": [43, 73]}


def check(expected, *args, pages=(OLD, IDS, SAMPLE)):
    with patch.object(cli, "fetch_json", side_effect=pages) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main(["--kind", "ramp", *args, "--json"]) == expected, output.getvalue()[:300]
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"] == cli.LAYER and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert fetch.call_count == len(pages)
        for i, call in enumerate(fetch.call_args_list[1:]):
            params = parse_qs(urlsplit(call.args[0]).query)
            assert params["where"] == ["data_status = 'Public' AND category IN ('Boat Ramp')"]
            if i:
                assert params["resultOffset"] == [str(i - 1)]
        return data


def checks():
    for args in [(" ",), ("--kind", "unknown"), ("--bbox", "173,nan,174,-34")]:
        check(2, *args, pages=())
    check(2, "absent")
    check(2, "--bbox", "0,0,1,1", "--format", "geojson")
    data = check(0, "Māngonui")
    assert len(data["results"]) == data["meta"]["total"] == 2 and data["meta"]["paging_complete"]
    assert data["meta"]["latest_data"].startswith("2020") and "stale" in str(data["meta"]["warnings"])
    first = dict(SAMPLE, features=SAMPLE["features"][:1], exceededTransferLimit=True)
    last = dict(SAMPLE, features=SAMPLE["features"][1:])
    data = check(0, "Doubtless", "--format", "geojson", "--bbox", "173.526,-34.988,173.529,-34.986",
                 pages=(OLD, IDS, first, last))
    assert data["meta"]["listed"] == 2 and data["meta"]["total"] == 1
    assert data["features"][0]["geometry"]["coordinates"] == [173.52757060010177, -34.98741614289938]
    bad = deepcopy(SAMPLE)
    bad["features"][0]["attributes"]["system_name"] = None
    assert check(0, pages=(OLD, IDS, bad))["results"][0]["name"] is None
    for changes in ({"attributes": {"data_status": "Other"}}, {"attributes": {"category": "Park"}}):
        bad = deepcopy(SAMPLE)
        for key, fields in changes.items():
            bad["features"][0][key].update(fields)
        check(6, pages=(OLD, IDS, bad))
    for page in [{}, last, dict(SAMPLE, features=[]), dict(SAMPLE, spatialReference={"wkid": 2193})]:
        check(6, pages=(OLD, IDS, page))
    check(6, pages=(OLD, IDS, first, dict(first, exceededTransferLimit=False)))
    index, blank = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    check(6, pages=(OLD, index, {"features": []}))
    check(6, pages=(OLD, index, dict(blank, nextRecord=1)))
    full = dict(SAMPLE, features=[], exceededTransferLimit=False)
    check(0, pages=(OLD, {"objectIds": []}, full))
    check(6, pages=(OLD, index, dict(full, geometryType="invalid")))
    check(6, pages=(OLD, index, dict(full, fields="offline")))
    check(6, pages=(OLD, IDS, dict(first, exceededTransferLimit="false")))
    empty = check(0, pages=(OLD, index, blank))
    assert empty["results"] == [] and any("listed" in w for w in empty["meta"]["warnings"])
    check(6, pages=(OLD, index, SAMPLE))
    check(6, pages=(OLD, index, dict(blank, exceededTransferLimit=True)))
    check(6, pages=(dict(OLD, editingInfo={"dataLastEditDate": 9999999999999}),))
    check(4, pages=(cli.nzfetch.Blocked("403"),))
    check(4, pages=(OLD, {"error": {"code": 429}}))
    check(5, pages=(cli.nzfetch.FetchError("timeout"),))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(4, pages=(limited,))["error"]["retry_after"] == "120"


def check_partial():
    first = dict(SAMPLE, features=SAMPLE["features"][:1], exceededTransferLimit=True)
    last = dict(SAMPLE, features=SAMPLE["features"][1:])
    for x in (None, 17):
        broken = deepcopy(first)
        broken["features"][0]["geometry"]["x"] = x
        pages = (OLD, IDS, broken, last)
        data = check(0, "Te–Hiku", "--format", "geojson", pages=pages)
        assert data["features"][0]["properties"]["id"] == 73
        meta = data["meta"]
        assert meta["listed"] == 2 and meta["partial"] and meta["skipped_count"] == 1
        assert "#43 Mangonui" in meta["skipped"][0] and "Skipped 1" in str(meta["warnings"])
        assert "43" in check(6, "Western side", pages=pages)["error"]["message"]
    bad = deepcopy(SAMPLE)
    del bad["features"][1]["attributes"]["location"]
    assert check(0, pages=(OLD, IDS, bad))["results"][0]["id"] == 43
    bad["features"][1] = None
    assert "#73" in check(0, pages=(OLD, IDS, bad))["meta"]["skipped"][0]
    bad["features"][0] = None
    check(6, pages=(OLD, IDS, bad))
    assert check(0, "Te Hiku")["meta"]["total"] == 2
    check(2, "Hiku")
    page = deepcopy(SAMPLE)
    for feature, kind in zip(page["features"], ("Jetty", "Wharf")):
        feature["attributes"].update(category="Wharf or Jetty", asset_sub_type=kind)
    with patch.object(cli, "fetch_json", side_effect=[OLD, IDS, page]):
        data = cli.lookup(["--kind", "jetty"])
    assert [r["asset_sub_type"] for r in data["results"]] == ["Jetty", "Wharf"]
    with patch.object(cli, "fetch_json", side_effect=[OLD, IDS, page]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--kind", "jetty"]) == 0
    assert "Wharf or Jetty (Wharf)" in out.getvalue()


def check_empty():
    index, blank = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli, "fetch_json", side_effect=[OLD, index, blank]):
            assert cli.main([] + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No mapped facilities listed" in out.getvalue()
    with patch.object(cli, "fetch_json", side_effect=[OLD, {"objectIds": [], "exceededTransferLimit": True}, blank]):
        assert cli.lookup([])["error"]["code"] == 6
    with patch.object(cli, "fetch_json", side_effect=[OLD, IDS, SAMPLE]):
        data = cli.lookup([])
        assert len(data["results"]) == 2 and "Playground" in str(data["meta"]["warnings"])


def check_redirects():
    url = cli.LAYER + "/query?where=category%3D%27Park%27&f=json"
    path, query = url.split("?")
    final = path + "/?" + "&".join(reversed(query.split("&"))).replace("+", "%20")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"{}", "application/json", final)):
        assert cli.fetch_json(url) == {}
    for target in (path, path + "/other?" + query, url + "&" + query):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"{}", "application/json", target)):
            try:
                cli.fetch_json(url)
            except ValueError:
                continue
            raise AssertionError("Changed query accepted")


def check_legacy_fields():
    page = deepcopy(SAMPLE)
    for feature in page["features"]:
        del feature["attributes"]["asset_sub_type"]
    rows = check(0, "Māngonui", pages=(OLD, IDS, page))["results"]
    assert [r["id"] for r in rows] == [43, 73] and all(r["asset_sub_type"] is None for r in rows)


def check_filter_without_id():
    for change in ({"category": "Park"}, {"data_status": "Other"}):
        page = deepcopy(SAMPLE)
        page["features"][0]["attributes"].update(OBJECTID=None, **change)
        check(6, pages=(OLD, IDS, page))


if __name__ == "__main__":
    check_legacy_fields()
    check_filter_without_id()
    check_partial()
    check_redirects()
    check_empty()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["filters", "geometry", "coverage", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
