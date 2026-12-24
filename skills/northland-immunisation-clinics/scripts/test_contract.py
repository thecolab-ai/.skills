#!/usr/bin/env python3
"""Offline checks for schedule blocks, date and errors."""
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
    result = invoke(0, ["--search", "whangarei"])
    assert result["meta"]["paging_complete"] and "outdated" in result["meta"]["notice"]
    assert result["meta"]["areas"] == 2 and result["meta"]["total"] == 1
    assert "One-off" in result["results"][0]["warning"]
    van, = invoke(0, ["--search", "van"])["results"]
    assert van["links"] == ["https://example.org/schedule"]
    assert "[contact omitted]" in van["schedule"][-1]
    for old, new in (("</html>", ""), ("2026", "2099"), ("accordion-body", "changed"),
                     ("</li>", ""), ("accordion-header", "unknown"), ("<h3 ", "<h4 "),
                     ("https://", "ftp://"), ("9am", "unknown"), ("Mobile", "Whangārei")):
        invoke(6, body=BODY.replace(old, new))
    invoke(6, body="")
    for args in (["--page", "2"], ["--search", " "], ["--search", "unlisted"]):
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
