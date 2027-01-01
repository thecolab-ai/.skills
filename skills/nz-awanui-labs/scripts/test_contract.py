#!/usr/bin/env python3
"""Offline directory tests."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import DATA, PAGE, fixture


def invoke(code, args=("auckland",), page=PAGE, body=DATA):
    out = io.StringIO()
    data = json.loads(body) if isinstance(body, str) else body
    with redirect_stdout(out), patch.object(cli, "fetch_text", side_effect=[page]), patch.object(
            cli, "fetch_json", side_effect=[data]):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"].startswith(cli.HOME) and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    data = invoke(0)
    assert data["meta"]["total"] == 2 and data["meta"]["data_url"].endswith("website=labtests")
    hidden = PAGE.replace("<li>", "<!--<li>").replace("</li>", "</li>-->")
    notice = invoke(0, page=hidden)["meta"]
    assert "holiday hours" not in notice["regional_text"] and notice["regional_links"] == []
    for term in ("Kaka", "0123", "5 sample"):
        data = invoke(0, ["auckland", "--search", term])
        assert data["meta"]["returned"] == 1 and data["results"][0]["name"].startswith("Kākā")
    for args in ([], ["unknown"], ["auckland", "--page", "2"], ["auckland", "--search", " "],
                 ["auckland", "--search", "zzzz"]):
        invoke(2, args)
    for old, new in (("2025", "2099"), ("labtests", "other"), ("entry-content", "new"), ("</html>", "")):
        invoke(6, page=PAGE.replace(old, new))
    invalid_site = (Path(__file__).resolve().parents[1] / "tests/fixtures/invalid-site.json").read_text()
    for raw in ({}, invalid_site, DATA.replace("map_data", "new")):
        invoke(6, body=raw)
    for altered in (DATA.replace("0123", "0124", 1), DATA.replace('"id": 15', '"id": []'),
                    DATA.replace('"id": 15', '"other": 15')):
        partial = invoke(0, body=altered)
        assert [r["name"] for r in partial["results"]] == ["Second Centre"]
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert "Kākā" in partial["meta"]["skipped"][0]
        assert invoke(6, ["auckland", "--search", "Kaka"], body=altered)["meta"]["skipped_count"] == 1
    extra = json.loads(DATA)
    extra["map_data"].append(dict(id=23, name="Orphan"))
    assert "Orphan" in invoke(0, body=extra)["meta"]["skipped"][0]
    duplicate = json.loads(DATA)
    duplicate["map_data"].append(duplicate["map_data"][0])
    result = invoke(0, body=duplicate)
    assert result["meta"]["skipped_count"] == 1 and "Second Centre" in result["meta"]["skipped"][0]
    assert len(result["results"]) == 1
    page = PAGE.replace("north/auckland", "south/canterbury").replace("labtests", "canterbury-scl")
    with patch.object(cli, "fetch_text", return_value=page) as fetch, patch.object(
            cli, "fetch_json", return_value=json.loads(DATA)):
        result = cli.run(["Canterbury", "--search", "Kaka"])
        url = cli.HOME + "south/canterbury/for-patients/collection-centres/"
        assert fetch.call_args.args[0] == result["meta"]["source_url"] == url
        assert "/south/canterbury/collection-centre/sample/" in result["results"][0]["url"]
    page = PAGE.replace("north/auckland", "central/hawkesbay").replace("labtests", "hawkes-bay-scl")
    details = json.loads(DATA)
    for record in (details["west"]["data"][0], details["map_data"][1]):
        record.update(street="5 Sample Road,", phone_number="Book a lab test online here<br>Enquiries 123",
                      services="Weekdays only", payment_facilities="EFTPOS,<BR>Credit",
                      test_type=["Example test"], accessibility=["Translation"], location_type=["Drop off location"])
    first, second = invoke(0, ["Hāwke’s–Bay"], page=page, body=details)["results"]
    assert first["address"] == "5 Sample Road, Example, 0123"
    # A previously copied address should still find the cleaned listing.
    previous = invoke(0, ["auckland", "--search", "5 Sample Road,, Example, Example, 0123"], body=details)
    assert previous["results"][0]["address"] == first["address"]
    assert previous["meta"]["returned"] == 1
    assert first["services"] == "Weekdays only" and first["test_type"] == ["Example test"]
    assert first["accessibility"] == ["Translation"] and first["location_type"] == ["Drop off location"]
    assert first["phone_number"] == "Enquiries 123" and first["payment_facilities"] == "EFTPOS, Credit"
    assert second["accessibility"] is None
    with patch.object(cli, "fetch_text", return_value=PAGE), patch.object(cli, "fetch_json", return_value=details), \
            redirect_stdout(io.StringIO()) as output:
        assert cli.main(["auckland"]) == 0
        assert all(x in output.getvalue() for x in ("Translation", "Example test", "EFTPOS, Credit", "Enquiries 123"))
    assert invoke(2, ["auckland", "--search", "absent"])["meta"]["total"] == 2
    for record in (details["west"]["data"][0], details["map_data"][1]):
        record["accessibility"] = [42]
    assert "accessibility" in invoke(0, body=details)["meta"]["issues"][0]
    data = invoke(0, body=DATA.replace('["By appointment"]', '[]'))
    assert data["meta"]["partial"] and data["results"][1]["opening_hours"] is None
    data = invoke(0, body=DATA.replace('"second"', '"../second"'))
    assert data["meta"]["skipped_count"] == 1 and "16" in data["meta"]["skipped"][0]
    invoke(4, page=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, body=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    invoke(5, body=cli.nzfetch.FetchError("timeout"))


def check_api_errors():
    from io import StringIO

    def response(url, **options):
        body = {"code": "rest_error", "message": "Service error", "data": {"status": status}}
        return json.dumps(body).encode(), "application/json", url

    for status, expected in ((429, 4), (403, 4), (503, 5), (400, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response), patch.object(cli, "fetch_text", return_value=PAGE), redirect_stdout(StringIO()) as out:
            assert cli.main(["auckland", "--json"]) == expected, out.getvalue()
        assert json.loads(out.getvalue())["error"]["code"] == expected


if __name__ == "__main__":
    check_api_errors()
    body = json.loads(DATA)
    body["map_data"] = []
    for key in body.keys() - {"map_data"}:
        body[key]["data"] = []
    mixed = json.loads(DATA)
    mixed["vacant"] = dict(title="Sample East", slug="vacant", data=[])
    data = invoke(0, body=mixed)
    assert len(data["results"]) == 2 and data["meta"]["partial"]
    assert "Sample East" in data["meta"]["issues"][0]
    invoke(6, ["auckland", "--search", "absent"], body=mixed)
    invoke(6, body=body)
    invoke(6, ["auckland", "--search", "absent"], body=body)
    url = cli.HOME + "north/auckland/collection-centres/"
    api = cli.API + "labtests"
    for final, code in ((api.replace("/?", "?"), 0), (api.split("?")[0], 6), (cli.API + "norpath", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                (PAGE.encode(), "", url), (DATA.encode(), "", final)]):
            assert cli.run(["auckland"]).get("error", {}).get("code", 0) == code
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
