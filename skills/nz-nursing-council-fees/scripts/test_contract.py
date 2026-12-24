#!/usr/bin/env python3
"""Exercise the Council tables offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixture


def invoke(code, args=(), body=SAMPLE):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", side_effect=[body]):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    assert invoke(0)["meta"]["total"] == 2
    data = invoke(0, ["--section", "apc"])
    assert data["meta"]["returned"] == 1 and data["results"][0]["fee_payable"] == "$19.50"
    assert "latest_data" not in data["meta"] and "APC" in data["meta"]["apc_note"]
    args = ["--section", "International", "--service", "TRANS-TASMAN"]
    assert invoke(0, args)["results"][0]["fee_payable"] == "$1,200.00"
    for args2 in (["--service", " "], ["--section", "unknown"], ["--service", "other"], ["--page", "2"]):
        invoke(2, args2)
    for old, new in (("Fee payable", "Fee elsewhere"), ('id="example"', 'id="other"'),
                     ("</html>", ""), ("<td>", '<td colspan="2">'), ("Example APC", "Unclear"),
                     ("</body>", '<link rel="next"></body>')):
        invoke(6, body=SAMPLE.replace(old, new, 1))
    for value in ("TBC", "", "$1,20.00"):
        body = SAMPLE.replace("$1,200.00", value)
        part = invoke(0, body=body)
        assert part["meta"]["partial"] and part["meta"]["skipped_count"] == 1
        assert "Trans-Tasman" in part["meta"]["skipped"][0] and len(part["results"]) == 1
        invoke(6, args, body)
    invoke(6, body="")
    invoke(6, body=SAMPLE.replace("</html>", "<a class='next' href='/Fees/2'>&rarr;</a></html>"))
    invoke(4, body=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, body=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    invoke(5, body=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
