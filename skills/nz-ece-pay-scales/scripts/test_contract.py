#!/usr/bin/env python3
"""Verify dated columns and incomplete table handling without network access."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import BODY, fixture


def invoke(code, body=BODY, args=("base",), error=None):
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
    result = invoke(0)
    assert result["meta"]["paging_complete"] and "outdated" in result["meta"]["notice"]
    assert result["results"][0]["qualification_notations"] == "P1E, P2E, P3E"
    manager = (BODY.split("<table>")[1].split("</table>")[0]
               .replace("<th>Qualification Group Notations</th>", "")
               .replace("<td>1</td><td>P1E, P2E, P3E</td>", "<td>K2, K3, K4</td>"))
    row, = cli.rates(manager, ["K2, K3, K4"], True)
    assert row["role"] == "management" and row["qualification_notations"] is None
    for old, new in (("</html>", ""), ("2024", "2099"), ("40-hour", "38-hour"),
                     ("$60,000", ""), ("$29.00", "$29"), ("<td>1", "<td>2"), ("December", "October"),
                     ("hourly", "monthly"), ("</tbody>", ""), ("<td>P1E, P2E, P3E</td>", "")):
        invoke(6, BODY.replace(old, new))
    invoke(6, "")
    invoke(6, args=["full"])
    for args in (["base", "--step", "2"], ["parity", "--step", "K3"], ["full", "--step", "K1"],
                 ["another"], ["base", "--page", "2"]):
        invoke(2, args=args)
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
