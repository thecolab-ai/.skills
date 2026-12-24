#!/usr/bin/env python3
"""Offline search and public detail checks."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SEARCH, ENTRY = [json.loads((SKILL / f"tests/fixtures/{key}.json").read_text(encoding="utf-8"))
                 for key in ("search", "lookup")]
ROW = SEARCH["details"]["results"][0]
OTHER = {"id": 999998, "fullname": "Second Sample"}
MULTI = {"status": "ok", "details": {"results": [OTHER, ROW]}}


def read(first=SEARCH, second=ENTRY, args=("--name", "Sample")):
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[first, second]) as fetch, \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 23)):
        result = cli.run([*args, "--json"])
        if fetch.call_count > 1:
            assert fetch.call_args.args[0].endswith("/lookup?id=999999")
        return result


def detail(**changes):
    return dict(ENTRY, details=dict(ENTRY["details"], **changes))


def fixtures():
    out = read(second=detail(hpi="omit", workaddress="omit"))
    item, = out["results"]
    assert item["registration_date"] == "2018-09-23" and item["number"] == "999999"
    assert item["conditions"] == "N/A" and "omit" not in str(out)
    assert read(second=detail(conditions=" "))["results"][0]["conditions"] is None
    many = read(MULTI, AssertionError("Unexpected lookup"))
    assert not many["meta"]["details_included"] and many["meta"]["returned"] == 2
    assert many["meta"]["total"] is None and many["meta"]["paging_complete"] is None
    assert read(MULTI, args=["--number", "999999"])["results"] == [item]


def hostile():
    for args in ([], ["--number", "x"], ["--number", "999997"], ["--name", "X"], ["--name", "123"]):
        assert read(args=args)["error"]["code"] == 2
    assert read(dict(SEARCH, details={"results": []}))["error"]["code"] == 2
    for bad in ({}, dict(SEARCH, status="failed"), dict(SEARCH, details={"results": [ROW, ROW]}),
                dict(SEARCH, details={"results": [ROW], "next": 2}), dict(SEARCH, details={"results": [{}]})):
        assert read(bad)["error"]["code"] == 6
    for bad in (detail(id=123456), detail(fullname="Changed"), detail(regdate="20/02/2027"),
                detail(regdate="31/02/2018"), detail(status=""), detail(scopeofpractice=None), {}):
        out = read(second=bad)
        assert not out["results"] and out["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        failure = read(second=exc)
        assert failure["error"]["code"] == code
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert failure["error"]["retry_after"] == "45"


if __name__ == "__main__":
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
