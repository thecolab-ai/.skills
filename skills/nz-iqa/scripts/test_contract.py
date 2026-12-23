#!/usr/bin/env python3
"""Verify dated schedule, qualifications, paging and failures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import FEES, WAIT, fixture


def invoke(code, page, command="fees-2027"):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
        assert cli.main([command, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["publisher"] == cli.OWNER
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check():
    fixture()
    fees = invoke(0, FEES)
    assert fees["meta"]["effective_from"] == "2027-01-01" and fees["meta"]["source_url"] == cli.FEES
    assert fees["meta"]["total"] == len(fees["results"]) == 7
    banner = '<div data-element="sitebanner" data-props="{&quot;content&quot;:&quot;Maintenance&quot;}"></div>'
    wait = invoke(0, banner + WAIT, "wait")
    assert wait["meta"]["alerts"] == ["Maintenance"] and "latest_data" not in wait["meta"]
    invoke(2, WAIT, "unknown")
    invoke(6, WAIT.replace("10 weeks", ""), "wait")
    invoke(6, banner.replace("content", "message") + WAIT, "wait")
    for old, new in (("</html>", ""), ("2027", "2025"), ("2026", "2030"), ("$445", "$0"),
                     ("in addition", "including"), ("waived", "unknown"), ("GST inclusive", "ex GST"),
                     ("<table>", '<table rel="next">'), ("Appeal", "Other")):
        invoke(6, FEES.replace(old, new))
    invoke(6, "")
    invoke(4, cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    invoke(5, cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
