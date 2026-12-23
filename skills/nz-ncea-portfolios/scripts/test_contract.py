#!/usr/bin/env python3
"""Offline checks for school submission dates, levels and errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import BODY, fixture


def invoke(code, args=(), body=BODY, error=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", return_value=body, side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"] == cli.URL
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check():
    fixture()
    result = invoke(0, ["--level", "scholarship", "--subject", "examp"])
    assert result["meta"]["paging_complete"] and result["meta"]["listed"] == 6
    row, = result["results"]
    assert row["level"] == "Scholarship" and row["school_deadline"] == "2027-10-27"
    for old, new in (("</html>", ""), ("2027", "2026"), ("Level 1", "Other"), ("Wednesday", "Friday"),
                     ('aria-rowindex="2"', 'aria-rowindex="4"'), ("Example 16", ""),
                     ("Schools", "Students"), ("sr-hide-desktop", "unexpected"),
                     ("</html>", '<a rel="next">Next</a></html>')):
        invoke(6, body=BODY.replace(old, new))
    invoke(6, body="")
    for args in (["--page", "2"], ["--subject", " "], ["--subject", "unlisted"], ["--level", "4"]):
        invoke(2, args)
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
