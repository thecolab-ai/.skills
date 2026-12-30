#!/usr/bin/env python3
"""Offline public plumbing register checks using a trimmed synthetic identity."""
import io
import json
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests" / "fixtures" / "listing.json").read_text(encoding="utf-8")
NUMBER = ["--number", "999999"]
NAME = ["--name", "Sample"]
EMPTY = json.loads((SKILL / "tests/fixtures/empty.json").read_text())


def response(body, status, final):
    def opened(request, timeout):
        if isinstance(body, Exception):
            raise body
        reply = io.BytesIO(body.encode())
        reply.status = status
        reply.headers = {}
        reply.geturl = lambda: final or request.full_url
        return reply
    return opened


def read(args, page=PAGE, status=200, final=None):
    with patch.object(cli.nztime, "now", return_value=datetime(2025, 6, 1)):
        with patch.object(cli.urllib.request.OpenerDirector, "open", side_effect=response(page, status, final)):
            return cli.run([*args, "--json"])


def fixtures():
    data = read(NUMBER)
    assert data["meta"]["paging_complete"] and "licenceNumber=999999" in data["meta"]["source_url"]
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["register_updated"] is None
    row, = data["results"]
    assert row["registrations"][0]["registered"] == "2021-01-15"
    entry, = row["licences"]
    assert entry["expiry"] == "2026-01-14" and entry["supervision_note"] == "Currently supervised"
    assert not entry["outside_listed_dates"]
    page = json.loads(PAGE)
    worker = page["publicRegisterContacts"][0]
    worker["licences"][0].update(supervision=None, licenceStatusCode="PEND", licenceConditions="Example",
                                 suspensionReason="Example", expiryDate="2025-02-01T12:00:00")
    entry = read(NUMBER, json.dumps(page))["results"][0]["licences"][0]
    assert entry["pending"] and entry["supervision_note"] == "Inactive pending supervision approval"
    assert entry["conditions_listed"] and entry["suspension_conditions_listed"] and entry["outside_listed_dates"]
    worker["licences"] = []
    page["totalCount"] = 21
    last = read([*NAME, "--page", "2"], json.dumps(page))
    assert "pageNumber=1" in last["meta"]["source_url"] and last["meta"]["next_page"] is None
    assert not last["meta"]["paging_complete"] and last["meta"]["total"] == 21
    assert last["results"][0]["registrations"] and not last["results"][0]["licences"]
    short = read(NAME, json.dumps(page))
    assert "error" not in short and short["meta"]["returned"] == 1 and short["meta"]["total"] == 21
    assert short["meta"]["next_page"] == 2 and not short["meta"]["paging_complete"]
    assert "discrepancy" in short["meta"]["notice"].lower() or "returned 1" in short["meta"]["notice"]
    single_short = dict(page, totalCount=2)
    discrep = read(NAME, json.dumps(single_short))
    assert "error" not in discrep and discrep["meta"]["returned"] == 1 and discrep["meta"]["total"] == 2
    assert discrep["meta"]["next_page"] is None and not discrep["meta"]["paging_complete"]
    assert discrep["meta"]["count_discrepancy"] == 1
    assert read(NAME, json.dumps({"publicRegisterContacts": [], "totalCount": 5}))["error"]["code"] == 6
    assert read(NAME, json.dumps(dict(page, totalCount=0)))["error"]["code"] == 6


def listing_checks():
    page = json.loads(PAGE)
    worker = page["publicRegisterContacts"][0]
    worker["licences"][0].update(licenceStatusName="Active", suspensionStartDate="2025-02-01T00:00:00",
                                 suspensionEndDate="2025-03-01T00:00:00")
    page["publicRegisterContacts"].extend([None, dict(worker, registrationNumber=123, licences=[{}])])
    page["totalCount"] = 3
    data = read(NAME, json.dumps(page))
    m = data["meta"]
    assert m["partial"] and m["skipped_count"] == 2 and m["skipped"] == ["page 1 entry 2", "number 123"]
    assert m["total"] == 3 and m["returned"] == 1 and m["count_discrepancy"] == 0
    assert "number 123" in m["notice"] and not m["paging_complete"]
    item = data["results"][0]["licences"][0]
    assert item["status_name"] == "Active" and item["status_code"] == "ACTV"
    assert item["suspension_start"] == "2025-02-01" and item["suspension_end"] == "2025-03-01"
    damaged = read(NUMBER, PAGE.replace("expiryDate", "missing"))
    assert damaged["error"]["code"] == 6 and damaged["meta"]["skipped"] == ["number 999999"]
    assert read(["--name", "unrelated"])["error"]["code"] == 6
    assert read(["--name", "“Sāmple–Worker”"])["results"][0]["number"] == 999999
    assert read(["--name", "S_mple"])["error"]["code"] == 2
    # A damaged licence does not make a duplicate identity safe to use.
    page["publicRegisterContacts"][-1]["registrationNumber"] = worker["registrationNumber"]
    assert read(NAME, json.dumps(page)).get("error", {}).get("code") == 6


def spelling_checks():
    straight = PAGE.replace("Sample", "D'Example")
    curly = PAGE.replace("Sample", "D’Example")
    args = ["--name", "D’Example"]

    def lookup(replies, page=1):
        with patch.object(cli, "fetch", side_effect=replies) as fetched:
            result = cli.run([*args, "--page", str(page)])
        assert "D%E2%80%99Example" in fetched.call_args_list[0].args[0]
        return result

    data = lookup([None, straight])
    assert data["meta"]["matched_query"] == "D'Example" and data["meta"]["alternate_search"]["total"] == 0
    assert "D%27Example" in data["meta"]["source_url"]
    data = lookup([curly, straight.replace('"totalCount": 1', '"totalCount": 23')])
    assert data["meta"]["total"] == 1 and data["meta"]["alternate_search"]["total"] == 23
    assert data["results"][0]["name"] == "D’Example Worker"
    assert lookup([None, None])["meta"]["total"] == 0
    assert lookup([None, ""])["error"]["code"] == 6
    later = lookup([None, straight.replace('"totalCount": 1', '"totalCount": 21')], 2)
    assert later["meta"]["page"] == 2 and "D%27Example" in later["meta"]["source_url"]
    assert lookup([curly, None], 2)["error"]["code"] == 2
    for failure in (cli.nzfetch.FetchError("offline"), "", cli.nzfetch.RateLimited("429", retry_after="30")):
        result = lookup([curly, failure])
        assert result["results"] and result["meta"]["partial"]
        meta = result["meta"]
        assert meta["matched_query"] == "D’Example" and "D%E2%80%99Example" in meta["source_url"]
        assert meta["alternate_search"]["total"] is None and "unknown" in meta["notice"]
        if isinstance(failure, cli.nzfetch.RateLimited):
            assert meta["alternate_search"]["retry_after"] == "30"
    assert lookup([None, cli.nzfetch.FetchError("offline")])["error"]["code"] == 5


def fragment_checks():
    for fragment in ("D'", "D’", "'Example", "’Example"):
        assert cli.name_query(fragment) == fragment
    assert cli.name_query("‘D’Example’") == "D’Example"
    assert cli.name_query("'D'Example'") == "D'Example"


def hostile():
    for args in ([], ["--number", "x"], ["--name", " "], [*NAME, "--page", "0"], [*NUMBER, "--page", "2"]):
        assert read(args)["error"]["code"] == 2
    for body in ("", " ", "<html>Maintenance</html>"):
        assert read(NAME, body)["error"]["code"] == 6
    assert read(NAME, PAGE, 204)["error"]["code"] == 6
    assert read(NAME, "", 204, cli.SEARCH)["error"]["code"] == 6
    assert read([*NAME, "--page", "2"], "", 204)["error"]["code"] == 2
    assert read(NUMBER, "", 204)["meta"]["total"] == 0
    limited = cli.urllib.error.HTTPError(cli.SEARCH, 429, "slow down", {"Retry-After": "30"}, None)
    assert read(NAME, limited)["error"]["retry_after"] == "30"
    assert read(NAME, TimeoutError())["error"]["code"] == 5
    unavailable = cli.urllib.error.HTTPError(cli.SEARCH, 503, "offline", {"Retry-After": "60"}, None)
    failure = read(NAME, unavailable)["error"]
    assert failure["code"] == 5 and failure["retry_after"] == "60"
    assert read(NAME, PAGE.replace('"totalCount":', '"totalCount": 0, "totalCount":'))["error"]["code"] == 6
    assert read(NAME, final=cli.SEARCH)["error"]["code"] == 6
    empty = json.dumps(dict(json.loads(PAGE), totalCount=0, publicRegisterContacts=[]))
    assert read(NAME, empty)["error"]["code"] == 6
    assert read([*NAME, "--page", "2"], empty)["error"]["code"] == 2
    for bad in (PAGE[:-5], PAGE.replace("totalCount", "count"), PAGE.replace("999999", "123456"),
                PAGE.replace("ACTV", "unknown"), PAGE.replace("2026-", "2024-"),
                PAGE.replace("expiryDate", "expiry"), PAGE.replace("supervisor", "new")):
        data = read(NUMBER, bad)
        assert not data["results"] and data["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        result = read(NAME, exc)
        assert result["error"]["code"] == code and not result["results"]
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert result["error"]["retry_after"] == "45"


def check_empty():
    from contextlib import redirect_stdout

    args = ["--name", "Zzqxvzxq"]
    assert EMPTY["bytes"] == 0
    final = cli.SEARCH + "/?pageSize=20&name=Zzqxvzxq&currentlyLicensedOnly=false&pageNumber=0"
    assert read(args, "", EMPTY["status"], final)["meta"]["total"] == 0
    for changed in ("name=other", "name=Zzqxvzxq&name=other", "query=Zzqxvzxq"):
        assert read(args, "", 204, final.replace("name=Zzqxvzxq", changed))["error"]["code"] == 6
    for flags in ([], ["--json"]):
        reply = response("", EMPTY["status"], EMPTY["url"])
        with patch.object(cli.urllib.request.OpenerDirector, "open", side_effect=reply), redirect_stdout(io.StringIO()) as out:
            assert cli.main([*args, *flags]) == 0, out.getvalue()
        assert "None listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


if __name__ == "__main__":
    check_empty()
    fixtures()
    listing_checks()
    spelling_checks()
    fragment_checks()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
