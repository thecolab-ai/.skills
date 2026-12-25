#!/usr/bin/env python3
"""Exercise the East Care tables offline."""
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
    assert invoke(0)["meta"]["returned"] == 10
    for service in ("urgent", "acc"):
        data = invoke(0, ["--service", service])
        assert all(r["service"] == service for r in data["results"])
        assert data["meta"]["returned"] == 5 and len(data["meta"]["notes"]) == 5
    invoke(2, ["--service", "unknown"])
    invoke(2, ["--page", "2"])
    for old, new in (("11 pm", "9 pm"), ("<td>$10</td>", ""), ("CSC Holder", "New"),
                     ("ACC fees", "Urgent care fees"), ("2026", "2099"), ("</html>", ""),
                     ("<td>", '<td colspan="2">'), ("<li>C</li>", ""), ("$2.", "TBC."),
                     ("Payment terms", "Changed"), ("Non-residents", "Other")):
        invoke(6, body=SAMPLE.replace(old, new, 1))
    for value in ("TBC", "", "-"):
        mixed = SAMPLE.replace("$4", value, 1)
        acc = invoke(0, ["--service", "acc"], mixed)
        assert acc["meta"]["returned"] == 5 and not acc["meta"]["partial"]
        partial = invoke(0, body=mixed)
        meta = partial["meta"]
        assert meta["partial"] and meta["incomplete_rows"] == 1
        assert meta["unknown_rates"] == [dict(service="urgent", label="18+ years", hours="Mon – Fri 7am – 5 pm")]
        assert list(partial["results"][2]["rates"].values()) == [None, "$5"]
    invoke(6, body="")
    for link in ("<a rel='next' href='?page=2'>2</a>", "<a class='next' href='?page=2'>More</a>"):
        invoke(6, body=SAMPLE.replace("</html>", link + "</html>"))
    invoke(4, body=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, body=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    invoke(5, body=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
