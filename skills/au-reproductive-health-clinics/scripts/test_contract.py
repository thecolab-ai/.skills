#!/usr/bin/env python3
"""Offline clinic directory checks."""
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
    clinics = deepcopy(SAMPLES["pelvic"])
    clinics[2]["features"][0]["attributes"].update(Clinic_Name="Women’s Centre", Address="Winmalee\u00a0NSW")
    for term in ("Women's Centre", "Winmalee NSW"):
        hit, = fixture("pelvic", "--find", term, samples=clinics)["results"]
        assert hit["name"] == "Women’s Centre" and hit["address"] == "Winmalee\u00a0NSW"
    for argv in [["missing"], ["pelvic", "--state", "XX"], ["perinatal", "--find", " "],
                 ["perinatal", "--find", "absent"], ["pelvic", "--state", "WA"]]:
        assert fixture(*argv)["error"]["code"] == 2
    assert fixture("perinatal", now=NOW-timedelta(days=90))["error"]["code"] == 6
    for edit in [lambda x: x[0].update(snippet="no period"), lambda x: x[0].update(url="wrong"),
                 lambda x: x[2]["fields"].pop(), lambda x: x[2].update(exceededTransferLimit=True),
                 lambda x: x[2]["features"].pop(), lambda x: x[2].update(features=[]),
                 lambda x: x[2]["features"][0]["attributes"].update(OBJECTID=2),
                 lambda x: x[1].update(objectIds=[])]:
        samples = deepcopy(SAMPLES["perinatal"])
        edit(samples)
        assert fixture("perinatal", samples=samples)["error"]["code"] == 6
    samples = deepcopy(SAMPLES["perinatal"])
    samples[2]["features"][0]["attributes"].pop("Operational_Status")
    data = fixture("perinatal", samples=samples)
    assert data["meta"]["partial"] and "#1" in data["meta"]["skipped"][0] and len(data["results"]) == 2
    assert fixture("perinatal", "--find", "Tuggerah", samples=samples)["error"]["code"] == 6
    replies = iter(SAMPLES["pelvic"])

    def fetch(url, **kwargs):
        assert "Cairns" not in url
        return json.dumps(next(replies)).encode(), "application/json", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        assert cli.lookup(["pelvic", "--find", "Cairns"], NOW)["meta"]["returned"] == 1
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            reply = cli.lookup(["pelvic"])
        assert reply["error"]["code"] == code and not reply["results"]
        if exc.retry_after:
            assert reply["error"]["retry_after"] == "20"


def check_details():
    import io
    from contextlib import redirect_stdout

    hit, = fixture("perinatal", "--find", "Fairfield Hospital")["results"]
    assert hit["partner"] == "Fairfield Hospital" and hit["locality"] == "Prairiewood"
    for term in ("PHN701", "Northern Territory"):
        row, = fixture("pelvic", "--find", term)["results"]
        assert row["phn_code"] == "PHN701" and row["phn"] == "Northern Territory"
        assert row["postcode"] == "0810" and row["website"] == SAMPLES["pelvic"][2]["features"][1]["attributes"]["Website"]
    assert fixture("pelvic", "--find", "Northern")["error"]["code"] == 2
    sample = deepcopy(SAMPLES["pelvic"])
    sample[2]["features"][0] = None
    attrs = sample[2]["features"][1]["attributes"]
    attrs.update(Website="javascript:invalid", Address="Coconut Grove")
    result = fixture("pelvic", "--find", "0810", samples=sample)
    assert result["meta"]["skipped_count"] == 1 and "#25" in result["meta"]["skipped"][0]
    assert result["results"][0]["website"] is None
    assert fixture("pelvic", "--find", "Cairns", samples=sample)["error"]["code"] == 6
    sample[2]["features"].append(None)
    assert fixture("pelvic", samples=sample)["error"]["code"] == 6
    for prog, label in (("perinatal", "Partner Fairfield Hospital"), ("pelvic", "PHN Northern Territory PHN701")):
        with redirect_stdout(io.StringIO()) as out, patch.object(cli, "read", side_effect=SAMPLES[prog]):
            assert cli.main([prog]) == 0
        assert label in out.getvalue()
        if prog == "pelvic":
            assert row["website"] in out.getvalue()


def check_empty():
    import io
    from contextlib import redirect_stdout

    responses = deepcopy(SAMPLES["pelvic"])
    responses[1:] = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    bad = [*responses[:2], {"features": []}]
    assert fixture("pelvic", samples=bad)["error"]["code"] == 6
    full = deepcopy(SAMPLES["pelvic"])
    full[1]["objectIds"].clear()
    full[2]["features"].clear()
    assert "error" not in fixture("pelvic", samples=full)
    # Keep the point metadata returned on normal returnGeometry=false queries.
    full[2].update(responses[2], geometryType="esriGeometryPoint", spatialReference={"wkid": 4283})
    assert "error" not in fixture("pelvic", samples=full)
    full[2]["fields"].pop()
    assert fixture("pelvic", samples=full)["error"]["code"] == 6
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli, "read", side_effect=responses):
            assert cli.main(["pelvic"] + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No clinics listed" in out.getvalue()


def check_redirects():
    url = cli.BASE + "Perinatal_Mental_Health_Centres/FeatureServer/0/query?where=1%3D1&f=json"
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


def check_legacy_fields():
    for program, query, field in (("perinatal", "Tuggerah", "Partner"), ("pelvic", "Cāirns", "PHN_NAME23")):
        sample = deepcopy(SAMPLES[program])
        page = sample[2]
        page["fields"] = [f for f in page["fields"] if f["name"] != field]
        for feature in page["features"]:
            del feature["attributes"][field]
        result = fixture(program, "--find", query, samples=sample)
        assert len(result["results"]) == 1 and result["meta"]["skipped_count"] == 0
        assert result["meta"]["partial"] and field in result["meta"]["warning"]
        assert fixture(program, "--find", "absent", samples=sample)["error"]["code"] == 6


def check_pelvic_output():
    import io
    from contextlib import redirect_stdout

    sample = deepcopy(SAMPLES["pelvic"])
    sample[2]["features"][1]["attributes"]["Address"] = "Coconut Grove"
    with redirect_stdout(io.StringIO()) as out, patch.object(cli, "read", side_effect=sample):
        assert cli.main(["pelvic", "--find", "0810"]) == 0
    assert "0810" in out.getvalue()


def check_bad_port():
    assert cli.website("https://example.org:invalid/path") is None


if __name__ == "__main__":
    check_legacy_fields()
    check_pelvic_output()
    check_bad_port()
    check_details()
    check_redirects()
    check_empty()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    tests()
    print("[PASS] directory completeness, local filters, dates and outage cases")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
