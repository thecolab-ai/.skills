#!/usr/bin/env python3
"""Offline Long Paddock checks."""
import io
import json
from contextlib import redirect_stdout
from unittest.mock import patch

import cli
from smoke_test import DAY, ROOT, SUMMARY, TEXT, check_fixture, report
from contract_test import audit_skill


def invoke(code, *args, body=report(TEXT), summary=SUMMARY, year="2026", extra=0, error=None):
    out = io.StringIO()
    index = {"pdf": {"size": len(body) + extra}, "year": year, "month": "12", "day": "01"}
    with patch.object(cli, "today", return_value=DAY), redirect_stdout(out), \
         patch.object(cli.nzfetch, "fetch_json", side_effect=[error or index, summary]), \
         patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/pdf", "")):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["source_url"] and payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    return payload


def check_cli():
    data = invoke(0, "--council", "maranoa")
    assert data["meta"]["total"] == 4 and data["meta"]["paging_complete"]
    assert len(data["results"]) == 1 and data["results"][0]["extent"] == "Part"
    assert invoke(0)["meta"]["source_url"].endswith("/2026/20261201.pdf")
    invoke(2, "--council", "unknown")
    invoke(2, "--council", " ")
    invoke(2, "--bad")
    invoke(6, extra=1)
    invoke(6, year="2025")
    invoke(6, year="2027")
    invoke(6, body=b"")
    invoke(6, body=report(TEXT)[:-8])
    invoke(6, body=report(TEXT).replace(b"/Count 2", b"/Count 3"))
    for old, new in [("3 full", "2 full"), ("1 December", "2 December")]:
        invoke(6, summary={"html": SUMMARY["html"].replace(old, new)})
    for old, new in [(b"(ounc)", b"(other)"), (b"(Full)", b"(Part)"),
                     (b"161.66 724", b"219.77 724"), (b"(De)", b"(Ja)")]:
        invoke(6, body=report(TEXT.replace(old, new, 1)))
    invoke(6, body=report(TEXT.split(b"BT 1 0 0 1 62.664")[0]))
    invoke(4, error=cli.nzfetch.Blocked("blocked"))
    invoke(5, error=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    check_fixture()
    check_cli()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
