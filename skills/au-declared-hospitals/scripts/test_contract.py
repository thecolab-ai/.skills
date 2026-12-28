#!/usr/bin/env python3
"""Offline hospital map checks."""
from copy import deepcopy
from datetime import timedelta
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLES, NOW, fixture, check
from contract_test import run_contract_test


def tests():
    check()
    blank = deepcopy(SAMPLES["public"])
    blank[1:] = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    bad = [*blank[:2], {"features": []}]
    assert fixture("public", samples=bad)["error"]["code"] == 6
    full = deepcopy(SAMPLES["public"])
    full[1]["objectIds"].clear()
    full[2]["features"].clear()
    assert "error" not in fixture("public", samples=full)
    # Keep the point metadata returned on normal returnGeometry=false queries.
    full[2].update(blank[2], geometryType="esriGeometryPoint", spatialReference={"wkid": 4283})
    assert "error" not in fixture("public", samples=full)
    full[2]["fields"].pop()
    assert fixture("public", samples=full)["error"]["code"] == 6
    empty = fixture("public", samples=blank)
    assert empty["results"] == [] and "listed" in empty["meta"]["warning"]
    for argv in [["missing"], ["private", "--postcode", "810"], ["private", "--state", "XX"], ["public", "--find", " "],
                 ["public", "--find", "absent"], ["private", "--state", "WA"]]:
        assert fixture(*argv)["error"]["code"] == 2
    assert fixture("public", now=NOW-timedelta(days=180))["error"]["code"] == 6
    for edit in [lambda x: x[0].update(snippet="no period"), lambda x: x[0].update(url="wrong"),
                 lambda x: x[2]["fields"].pop(), lambda x: x[2].update(exceededTransferLimit=True),
                 lambda x: x[2]["features"].pop(), lambda x: x[2].update(features=[]),
                 lambda x: x[2]["features"][0]["attributes"].update(OBJECTID=332),
                 lambda x: x[1].update(objectIds=[])]:
        samples = deepcopy(SAMPLES["public"])
        edit(samples)
        assert fixture("public", samples=samples)["error"]["code"] == 6
    samples = deepcopy(SAMPLES["public"])
    samples[2]["features"][0]["attributes"].pop("HSPTL_TYP")
    data = fixture("public", samples=samples)
    assert data["meta"]["partial"] and "#213" in data["meta"]["skipped"][0] and len(data["results"]) == 2
    assert fixture("public", "--find", "Cairns", samples=samples)["error"]["code"] == 6
    samples = deepcopy(SAMPLES["public"])
    row = samples[2]["features"][0]["attributes"]
    row["DRVD_HSPTL_NM"] = "ST VINCENT'S HOSPITAL (DARLINGHURST)"
    found = fixture("public", "--find", "St. Vīncent’s Hospital Darlinghurst", samples=samples)
    assert found["results"][0]["name"] == row["DRVD_HSPTL_NM"]
    assert fixture("public", "--find", "(.)", samples=samples)["error"]["code"] == 2
    for text in ("(", ")"):
        assert fixture("public", "--find", text, samples=samples)["results"] == found["results"]
    for conflicting in ("332", 332.0, "9999", "332.0", "+332"):
        row["OBJECTID"] = conflicting
        assert fixture("public", samples=samples)["error"]["code"] == 6
    del row["OBJECTID"]
    data = fixture("public", samples=samples)
    assert len(data["results"]) == 2 and data["meta"]["skipped_count"] == 1
    assert row["DRVD_HSPTL_NM"] in data["meta"]["skipped"][0]
    samples[2]["features"][0] = None
    data = fixture("public", samples=samples)
    assert data["meta"]["partial"] and "#213" in data["meta"]["skipped"][0]
    assert fixture("public", "--find", "Cairns", samples=samples)["error"]["code"] == 6
    samples[2]["features"].pop()
    assert fixture("public", samples=samples)["error"]["code"] == 6
    replies = iter(SAMPLES["private"])

    def fetch(url, **kwargs):
        assert "Tiwi" not in url
        return json.dumps(next(replies)).encode(), "application/json", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        assert cli.lookup(["private", "--find", "Tiwi"], NOW)["meta"]["returned"] == 1
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            reply = cli.lookup(["private"])
        assert reply["error"]["code"] == code and not reply["results"]
        if exc.retry_after:
            assert reply["error"]["retry_after"] == "20"


def check_redirects():
    url = cli.BASE + "Declared_Public_Hospitals/FeatureServer/0/query?where=1%3D1&f=json"
    path, query = url.split("?")
    final = path + "/?" + "&".join(reversed(query.split("&"))).replace("+", "%20")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"{}", "application/json", final)):
        assert cli.read(url) == {}
    for target in (path, path + "/other?" + query, url + "&" + query):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"{}", "application/json", target)):
            try:
                cli.read(url)
            except ValueError:
                continue
            raise AssertionError("Changed query accepted")


if __name__ == "__main__":
    check_redirects()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    assert fixture("public", "--find", "Nōrthern–Beach’es")["results"]
    tests()
    print("[PASS] directory completeness, local filters, dates and outage cases")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
