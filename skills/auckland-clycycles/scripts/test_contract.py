#!/usr/bin/env python3
"""Verify package and repair coverage and error handling offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, PACKAGES, GROUPS, check_fixture


def run(args, code, page=PAGE):
    output = StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
            patch.multiple(cli, PACKAGES=PACKAGES, GROUPS=GROUPS), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"] == cli.URL
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    data = run(["labour", "--repair", "BRAKE"], 0)
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    assert data["results"][0]["group"] == "Fittings"
    assert run(["services"], 0)["results"][0]["base"] == "$50"
    for args in (["labour", "--repair", " "], ["labour", "--repair", "unknown"],
                 ["services", "--repair", "brake"], ["missing"]):
        run(args, 2)
    for old, new in ((" (per brake)", ""), ("from $", "$"), ("E-Bikes", "Bikes"),
                     ("Everything in Basic", "Special"), ("extra labour", "time"),
                     ("not include parts", "include parts"), ("<li>Example check</li>", ""),
                     ("Electrical", "Extra"), ("</html>", ""), ("<html>", '<a rel="next">'),
                     ("</html>", "<link href='/servicing?page=2' rel=next></html>"),
                     ("</html>", '<a href="/servicing?page=2"><span>Next</span></a></html>')):
        run(["labour"], 6, PAGE.replace(old, new))
    run(["services"], 6, "")
    run(["labour"], 5, cli.nzfetch.FetchError("down"))
    run(["labour"], 4, cli.nzfetch.Blocked("challenge"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(["services"], 4, limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["packages", "per-brake pricing", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
