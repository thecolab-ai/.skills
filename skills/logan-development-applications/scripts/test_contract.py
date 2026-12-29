#!/usr/bin/env python3
"""Verify Logan list boundaries, filters and pagination without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


def run(name, *args, page=None, count=2, code=0, responses=None):
    sample = SAMPLES[name]
    if responses is None:
        responses = [sample["layer"], {"count": count}, page or {"features": sample["features"]}]
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "fetch_json", side_effect=responses):
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        assert cli.main(["search", name, "--suburb", "Beenleigh", *args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    decided = run("decided")
    assert decided["results"][0]["LatestDecision_Date"] == "2026-12-10"
    assert decided["results"][1]["LatestDecision_Date"] is None
    assert decided["meta"]["paging_complete"]
    rows = SAMPLES["undecided"]["features"]
    first = run("undecided", "--limit", "1", page={"features": rows[:1], "exceededTransferLimit": True})
    assert first["meta"]["next_offset"] == 1
    assert first["results"][0]["Decision_Due_Date"] == "2027-01-25"
    last = run("undecided", "--offset", "1", page={"features": rows[1:]})
    assert last["meta"]["next_offset"] is None
    assert last["results"][0]["Decision_Due_Date"] is None
    assert last["results"][0]["Status"] == "Pending Information Request"
    return rows


def hostile():
    rows = SAMPLES["undecided"]["features"]
    run("decided", count=0, code=6)
    run("decided", "--offset", "1", count=0, code=2)
    run("undecided", "--offset", "2", code=2)
    run("undecided", "--limit", "0", code=2, responses=[])
    run("undecided", page={"features": rows[:1]}, code=6)
    run("undecided", page={"features": rows, "exceededTransferLimit": True}, code=6)
    run("undecided", page={"features": rows[:1] * 2}, code=6)
    mixed = run("undecided", page={"features": rows[:1] + [{"attributes": {}}]})
    assert mixed["meta"]["skipped"] == ["row 2 unnamed"] and len(mixed["results"]) == 1
    run("undecided", page={"features": [None, {"attributes": {}}]}, code=6)
    run("undecided", responses=[{"error": {"code": 500}}], code=5)
    run("undecided", responses=[cli.nzfetch.Blocked("403")], code=4)
    error = run("decided", code=4, responses=[cli.nzfetch.RateLimited("429", retry_after="45")])
    assert error["error"]["retry_after"] == "45"
    with patch.object(cli, "fetch_json", side_effect=AssertionError):
        for args in [["--suburb", ""], ["--address", "%"], ["--address", "a_b"], ["--region", "unknown"]]:
            assert cli.query(["search", "decided", *args])["error"]["code"] == 2
    sample = SAMPLES["decided"]
    old = dict(sample["layer"], editingInfo={"dataLastEditDate": 1609459200000})
    result = run("decided", responses=[old, {"count": 2}, {"features": sample["features"]}])
    assert "three days old" in result["meta"]["warning"] and len(result["results"]) == 2


def check_answers():
    from copy import deepcopy
    from urllib.parse import parse_qs, urlsplit

    sample = SAMPLES["decided"]
    row = deepcopy(sample["features"][0])
    attrs = row["attributes"]
    attrs.update(Application_Property_Address="3-5 Sample Street BEENLEIGH  QLD  4207",
                 Application_Property_Lot_Plan="RP123/4", Application_Property_Zone="Sample zone",
                 Application_Property_Division="12")
    for key, text, expected in [
            ("--suburb", " ‘Bēenleigh’ ", "= 'BEENLEIGH'"),
            ("--number", "sp–175–2026", "= 'SP/175/2026'"),
            ("--address", "3 – 5 Sample Street, Beenleigh QLD 4207",
             "LIKE '%3[- ]5[- ]SAMPLE[- ]STREET[- ]BEENLEIGH[- ][- ]QLD[- ][- ]4207%'"),
            ("--address", "Sāmple—Street", "LIKE '%SAMPLE[- ]STREET%'")]:
        responses = [sample["layer"], {"count": 1}, {"features": [row]}]
        with patch.object(cli, "fetch_json", side_effect=responses) as fetch:
            data = cli.query(["search", "decided", key, text])
        result, = data["results"]
        assert result["Property_Lot_Plan"] == "RP123/4" and result["Property_Zone"] == "Sample zone"
        assert result["Property_Division"] == "12"
        queries = [parse_qs(urlsplit(call.args[0]).query) for call in fetch.call_args_list[1:]]
        assert queries[0]["where"] == queries[1]["where"] and expected in queries[0]["where"][0]
        assert "Application_Property_Zone" in queries[1]["outFields"][0]
    assert cli.search_key("Property_Address", "O’Brien") == cli.search_key("Property_Address", "O'Brien")
    attrs["Application_Property_Address"] = "11 She-Oak Street LOGAN CENTRAL  QLD  4114"
    with patch.object(cli, "fetch_json", side_effect=responses) as fetch:
        result = cli.query(["search", "decided", "--address", "She Oak Street"])
    assert result["meta"]["returned"] == 1
    assert "SHE[- ]OAK[- ]STREET" in parse_qs(urlsplit(fetch.call_args[0][0]).query)["where"][0]
    broken = deepcopy(sample["features"])
    broken[0]["attributes"]["Application_LatestDecision_Date"] = 123
    page = {"features": broken, "exceededTransferLimit": True}
    data = run("decided", "--limit", "2", count=3, page=page)
    meta = data["meta"]
    assert meta["returned"] == 1 and meta["next_offset"] == 2 and meta["total"] == 3
    assert meta["partial"] and meta["skipped_count"] == 1 and "#13323 SP/175/2026" in meta["warning"]
    assert data["results"][0]["Number"] == "SP/164/2026"
    broken[0]["attributes"]["Application_Property_Suburb"] = "OTHER"
    run("decided", "--limit", "2", count=3, page=page, code=6)


def check_empty():
    sample = SAMPLES["decided"]
    responses = [sample["layer"], *json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())]
    assert run("decided", count=0, page={"features": []})["meta"]["total"] == 0
    names = ["OBJECTID", "PDonline_Link"] + ["Application_" + f for f in cli.COMMON + cli.LAYERS["decided"]]
    full = dict(responses[2], fields=[{"name": name} for name in names],
                geometryType="esriGeometryPoint", spatialReference={"wkid": 7856})
    assert run("decided", count=0, page=full)["meta"]["total"] == 0
    run("decided", count=0, page=dict(full, fields=[]), code=6)
    run("decided", count=0, page={"features": [], "message": "offline"}, code=6)
    run("decided", count=0, page=dict(responses[2], nextRecord=1), code=6)
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli, "fetch_json", side_effect=responses):
            assert cli.main(["search", "decided", "--suburb", "Beenleigh"] + flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "listed" in out.getvalue()
    responses[1]["exceededTransferLimit"] = True
    with patch.object(cli, "fetch_json", side_effect=responses):
        assert cli.query(["search", "decided", "--suburb", "Beenleigh"])["error"]["code"] == 6


def check_redirects():
    url = cli.ROOT + "/Logan_City_Decided_Development_Applications/FeatureServer/0/query?f=json&where=1%3D0"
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
    from copy import deepcopy

    page = deepcopy(SAMPLES["decided"]["features"])
    for feature in page:
        for field in ("Lot_Plan", "Zone", "Division"):
            del feature["attributes"]["Application_Property_" + field]
    rows = run("decided", page={"features": page})["results"]
    assert len(rows) == 2 and rows[0]["Property_Lot_Plan"] is None


def check_literal_address():
    from copy import deepcopy
    from urllib.parse import parse_qs, urlsplit

    sample = SAMPLES["decided"]
    row = deepcopy(sample["features"][0])
    for query, term in (("THE PROMENADE - BROWNS PLAINS", "THE PROMENADE - BROWNS PLAINS"),
                        ("Thē Promenade – Browns Plains", "THE PROMENADE - BROWNS PLAINS"),
                        ("O’Brien Street", "O'Brien Street")):
        row["attributes"]["Application_Property_Address"] = term + " 4 Myola Street"
        responses = [sample["layer"], {"count": 1}, {"features": [row]}]
        with patch.object(cli, "fetch_json", side_effect=responses) as fetch:
            data = cli.query(["search", "decided", "--address", query])
        assert len(data["results"]) == 1
        for call in fetch.call_args_list[1:]:
            where = parse_qs(urlsplit(call.args[0]).query)["where"][0]
            assert "LIKE '%" + term.upper().replace("'", "''") + "%'" in where


if __name__ == "__main__":
    check_legacy_fields()
    check_literal_address()
    check_answers()
    check_redirects()
    check_empty()
    report = audit_skill(ROOT)
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
