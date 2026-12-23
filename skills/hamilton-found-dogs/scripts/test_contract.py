#!/usr/bin/env python3
"""Offline checks for found dates, repeated entries and errors."""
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
    result = invoke(0, ["--location", "nawton", "--gender", "male", "--found", "2024-12-21"])
    assert result["meta"]["paging_complete"] and "outdated" in result["meta"]["notice"]
    assert result["meta"]["latest_data"] == "2024-12-21"
    first = BODY.split("<tbody>")[1].split("</tbody>")[0]
    doubled = BODY.replace(first, first+first)
    rows = invoke(0, ["--breed", "EXAMPLE", "--colour", "White"], doubled)["results"]
    assert [r["row"] for r in rows] == [1, 2] and all(r["identical_rows"] == 2 for r in rows)
    assert invoke(0, body=BODY.replace("Black and White", ""))["results"][0]["colour"] is None
    for old, new in (("</html>", ""), ("2024", "2099"), ("Breed", "Group"),
                     ("</tr>", ""), ("Dec 21", "Dec 33"), (first, ""), ("</table>", 'rel="next"</table>')):
        invoke(6, body=BODY.replace(old, new))
    invoke(6, body="")
    for args in (["--page", "2"], ["--colour", " "], ["--gender", "female"], ["--gender", "other"],
                 ["--location", "unlisted"], ["--found", "2025-02-29"], ["--found", "2024-12-20"]):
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
