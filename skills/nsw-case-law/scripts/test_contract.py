#!/usr/bin/env python3
"""Offline NSW Caselaw and CLI checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill



def invoke(argv, body="", failure=None, expected=0):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(
            cli, "fetch_list", return_value=body, side_effect=failure):
        code = cli.main([*argv, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"].startswith(cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_index():
    smoke_test.check_fixture()
    sample = smoke_test.SAMPLE.read_text(encoding="utf-8")
    page = json.loads(sample)
    args = ["2026"]
    data = invoke(args, page)
    assert "OMIT" not in json.dumps(data) and data["meta"]["returned"] == 2
    assert data["meta"]["total"] == 3 and data["meta"]["paging_complete"]
    second = dict(page, number=1, totalElements=53, totalPages=2)
    result = invoke(args + ["--page", "2"], second)
    assert not result["meta"]["paging_complete"] and result["meta"]["next_page"] is None
    assert result["meta"]["first"] == 51 and "page=1" in result["meta"]["source_url"]
    for invalid in (["1998"], ["2026", "--page", "0"], ["2026", "--court", "ABC"], []):
        invoke(invalid, page, expected=2)
    invoke(args + ["--court", "NSWSC"], page, expected=6)
    invoke(args + ["--page", "2"], page, expected=6)
    for old, new in (("restricted", "other"), ("23 December", "22 December"), ("PUBLISHED", "DRAFT"),
                     ("DESC", "ASC"), ("[2026]", "[2025]")):
        invoke(args, json.loads(sample.replace(old, new)), expected=6)
    for altered in ({"totalElements": 4}, {"searchableDecisions": []}, {"totalPages": 2}):
        invoke(args, {**page, **altered}, expected=6)
    for flag in ({"restricted": True}, {"publicationStatus": "RESTRICTED"}):
        row = dict(page["searchableDecisions"][0], **flag)
        partial = dict(page, searchableDecisions=[row, *page["searchableDecisions"][1:]])
        result = invoke(args, partial)
        assert result["meta"]["restricted_omitted"] == 2 and "1746" not in json.dumps(result)
    invoke(args, dict(page, totalElements=0, totalPages=0, searchableDecisions=[]), expected=6)
    older = dict(page["searchableDecisions"][0])
    del older["lastPublishedDate"]
    # A contrary year in the separate index field is a filter conflict too.
    invoke(args, dict(page, searchableDecisions=[
        dict(older, mncYear=2025), *page["searchableDecisions"][1:]]), expected=6)
    # Neither title can safely be linked when two public records claim the same ID.
    duplicate = dict(older, mnc="[2026] NSWSC 1745", title="Conflicting matter")
    mixed = dict(page, searchableDecisions=[older, duplicate, page["searchableDecisions"][-1]])
    result = invoke(args, mixed)
    assert result["meta"]["skipped_count"] == 2 and result["meta"]["returned"] == 1
    assert older["id"] not in json.dumps(result)
    assert "corporate" not in json.dumps(result) and "Conflicting matter" not in json.dumps(result)
    subset = dict(page, totalElements=1, searchableDecisions=[older])
    assert invoke(args + ["--court", "nswsc"], subset)["results"][0]["last_published_at"] is None
    for bad in (None, dict(older, mnc="ABC"), dict(older, title=""), dict(older, decisionDate=0),
                dict(older, decisionDate=10**100), dict(older, publicationStatus="DRAFT")):
        mixed = dict(page, searchableDecisions=[bad, *page["searchableDecisions"][1:]])
        result = invoke(args, mixed)
        meta = result["meta"]
        assert meta["returned"] == meta["restricted_omitted"] == meta["skipped_count"] == 1
        assert "row 1" in meta["skipped"][0] and "row 1" in meta["note"]
        assert "corporate" not in json.dumps(result) and "OMIT" not in json.dumps(result)
        if bad and bad.get("publicationStatus") == "DRAFT":
            assert "1746" not in json.dumps(result)
        if bad and bad.get("title") == "":
            assert "[2026] NSWSC 1746" in meta["note"]
    for name in ("“Suprēme–Court”", "NSW–SC"):
        result = invoke(args + ["--court", name], subset)
        assert result["meta"]["court_filter"] == "NSWSC"
    lec = dict(older, courtDisplayName="Land and Environment Court", mnc="[2026] NSWLEC 1884",
               before="Example AC")
    for name in ("nswlec", "Land & Environment Court"):
        result = invoke(args + ["--court", name], dict(subset, searchableDecisions=[lec]))
        assert result["results"][0]["before"] == "Example AC"
        assert result["meta"]["source_url"].endswith(
            "?courts=54a634063004de94513d827f&courts=54a634063004de94513d8286&years=2026&sort=decisionDate%2Cdesc&page=0&size=50")
    with redirect_stdout(io.StringIO()) as out, patch.object(
            cli, "fetch_list", return_value=dict(subset, searchableDecisions=[lec])):
        assert cli.main(args + ["--court", "NSWLEC"]) == 0
    assert "Before Example AC" in out.getvalue()
    assert invoke(args, subset)["results"][0]["before"] is None
    changed = dict(subset, searchableDecisions=[dict(older, before="<unverified>")])
    assert invoke(args, changed)["results"][0]["before"] is None
    invoke(args, failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke(args, failure=cli.nzfetch.FetchError("unavailable"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(args, failure=limited, expected=4)["error"]["retry_after"] == "45"


def check_empty():
    raw = smoke_test.SAMPLE.with_name("empty.json").read_bytes()
    empty = json.loads(raw)
    args = ["1999", "--court", "NSWCATAP"]
    past = invoke(args + ["--page", "2"], dict(empty, number=1), expected=2)
    assert "page 1" in past["error"]["message"].lower()
    invoke(args + ["--page", "2"], dict(empty, number=1, status="maintenance"), expected=6)
    url = cli.URL + "?tribunals=" + cli.COURTS["NSWCATAP"][1] + "&years=1999&sort=decisionDate%2Cdesc&page=0&size=50"
    equivalent = cli.URL + "/?size=50&page=0&sort=decisionDate,desc&years=1999&tribunals=" + cli.COURTS["NSWCATAP"][1]
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        for flags, final in [(["--json"], url), ([], equivalent)]:
            fetch.return_value = (raw, "application/json", final)
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main(args + flags) == 0
            assert fetch.call_args.args[0] == url
            if flags:
                data = json.loads(out.getvalue())
                assert data["results"] == [] and data["meta"]["source_url"] == url and data["meta"]["retrieved_at"]
            assert "No indexed decisions listed" in out.getvalue()
        for bad in (cli.URL, url.replace("list", "other"), url.replace("1999", "2000"),
                    url.replace("page=0", "page=1"), url + "&years=1999", equivalent.split("&tribunals")[0]):
            fetch.return_value = (raw, "application/json", bad)
            assert cli.run(args)["error"]["code"] == 6
        for bad in (b"", b"maintenance", b"{}", b"[]"):
            fetch.return_value = (bad, "application/json", url)
            assert cli.run(args)["error"]["code"] == 6
    for changes in ({"number": False}, {"error": "maintenance"}, {"totalPages": 1}, {"status": "maintenance"},
                    {"timed_out": True}):
        invoke(args, dict(empty, **changes), expected=6)


if __name__ == "__main__":
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_index()
        report["checks"].append("NSW publication flags, local dates, pagination and errors")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
