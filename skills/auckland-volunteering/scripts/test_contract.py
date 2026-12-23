#!/usr/bin/env python3
"""Offline volunteer role, paging and error checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, BODY, fixture


def invoke(code, body=BODY, args=ARGS, error=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", return_value=body, side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == "Volunteering Auckland"
    assert payload["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check_search():
    fixture()
    fixed = invoke(0, BODY.replace("0207", "2027"))["results"][0]
    assert fixed["start"] == "2027-04-30" and fixed["end"] == "2027-05-02"
    old = invoke(0, BODY.replace("30 April 2027 to 2 May 0207", "3 May 2013"))
    assert "passed" in old["results"][0]["warning"]
    pager = ('<ul class="pagination flex-wrap" role="navigation">'
             '<li aria-current="page"><span class="page-link">2</span></li>'
             '<li><a class="page-link" href="https://volunteeringauckland.org.nz/roles?type=2&amp;page=1">'
             '1</a></li></ul>')
    second = BODY.replace("</body>", pager + "</body>")
    assert invoke(0, second, [*ARGS, "--page", "2"])["meta"]["total"] == 11
    for bad in ("", BODY[:-10], second, BODY.replace("hours=3", "hours=2"), BODY.replace("cat=13", "cat=1"),
                BODY.replace("excerpt", "changed"), BODY.replace("Event", "Ongoing"),
                BODY.replace('class="meta"', 'class="info"'), BODY.replace('value="2"', 'value="1"')):
        invoke(6, bad)
    for args in (["--type", "bad"], ["--category", "missing"], ["--page", "0"]):
        invoke(2, args=args)
    invoke(2, BODY.replace("<h3>All Volunteer Roles:</h3>", "<h4>No roles available</h4>"))
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_search()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
