#!/usr/bin/env python3
"""Offline checks for intake and applicant exceptions and errors."""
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
    result = invoke(0, ["--year", "2027", "--programme", "maori"])
    assert result["meta"]["paging_complete"] and "outdated" in result["meta"]["notice"]
    assert result["meta"]["total"] == 2 and result["results"][0]["past_date"]
    assert invoke(0, ["--semester", "2"])["results"][0]["section"] is None
    for old, new in (("</html>", ""), ("2026", "2028"), ("18 November", "31 November"),
                     ("3 July 2026", ""), ("Semester Two", "Semester One"), ("<td>", "<th>"),
                     ("1 December", "15 December"), ("Programme of study", "Course"),
                     ("</table>", ""), ("</html>", '<a rel="next"></a></html>')):
        invoke(6, body=BODY.replace(old, new))
    invoke(6, body="")
    for args in (["--page", "2"], ["--year", "2038"], ["--programme", " "], ["--programme", "unlisted"],
                 ["--semester", "3"], ["--semester", "2", "--programme", "maori"]):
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
