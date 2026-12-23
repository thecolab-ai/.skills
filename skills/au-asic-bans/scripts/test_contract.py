#!/usr/bin/env python3
"""Offline ASIC register checks with synthetic persons."""
import json
import sys
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
ACN = ["--acn", "081 402 379", "--json"]
PER = ["--person", "Example, One", "--json"]


def fixtures():
    samples = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())

    def run(args=ACN, kind="org", replace=None, change=None, failure=None, truncate=False):
        package, body = deepcopy(samples[kind])
        resource = package["result"]["resources"][0]
        if replace:
            body = body.replace(*replace)
            resource["size"] = len(body.encode())
        if change:
            resource.update(change)
        blob = (body.encode()[:-1] if truncate else body.encode(), "text/csv", resource["url"])
        with patch.object(cli, "datetime", wraps=cli.datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_json", return_value=package, side_effect=failure) as info, \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=blob) as download:
            clock.now.return_value = datetime(2026, 12, 23)
            result = cli.run(args)
            for request in (info, download):
                if request.called:
                    assert request.call_args.kwargs["allowed_hosts"] == {"data.gov.au"}
            return result

    data = run()
    record, = data["results"]
    assert record["start_date"] == "2006-11-07" and record["end_as_listed"] == "2008-11-07"
    assert data["meta"]["latest_data"] == "2026-12-22T08:02" and data["meta"]["paging_finished"]
    assert run(["--acn", "008876033"])["results"][0]["end_as_listed"] is None
    permanent, = run(["--organisation", "m.a.i  pacific pty ltd"])["results"]
    assert permanent["end_as_listed"] == "Permanent banning" and permanent["date_warning"] is None
    print("[PASS] fixture calendar end, blank end and permanent label")

    people = run(PER, "per")
    assert people["meta"]["total"] == 2 and people["meta"]["latest_data"] == "2026-12-22T07:31"
    first, last = people["results"]
    assert first["document"] == "#000000000" and last["document"] == "#000000001"
    assert last["end_as_listed"] is None and last["comment"] == "No comment made"
    assert run(["--document", "000000001"], "per")["results"] == [last]
    changed = run(PER, "per", replace=("15/01/2004", "15/01/2001"))
    assert changed["results"][0]["date_warning"] and not changed["results"][1]["date_warning"]
    print("[PASS] fixture distinct namesakes, document match and conflicting source dates")

    for args in (["--acn", "123"], ["--organisation", "ABIA"], ["--person", "one"],
                 ["--document", "aa"], ["--page", "2", *ACN]):
        result = run(args)
        assert not result["results"] and result["error"]["code"] == 2
    for result in (run(replace=("BD_ORG_ACN", "ID")), run(truncate=True),
                   run(change={"description": "Banned and Disqualified Organisations extract as at 01/01/2026 10:00"}),
                   run(replace=("07/11/2008", "invalid"))):
        assert result["error"]["code"] == 6 and not result["results"]
    print("[PASS] fixture no match, bad arguments, truncation, changed columns, old or invalid dates")

    assert run(failure=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(failure=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = run(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="15"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "15"
    print("[PASS] fixture blocked, unavailable and rate limited requests")


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
