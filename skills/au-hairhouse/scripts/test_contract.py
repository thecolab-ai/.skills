#!/usr/bin/env python3
"""Exercise the CLI without any live requests."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture, XML, PAGE

ROOT = Path(__file__).resolve().parents[1]


def run(args, responses, code):
    output = StringIO()
    with patch.object(cli, "fetch", side_effect=responses), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z")
    assert result["meta"]["source_url"].startswith(cli.ROOT)
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    branches = ["branches", "sample west"]
    menu = ["menu", "sample-west"]
    index = run(branches, [XML], 0)
    assert index["results"][0]["lastmod"].endswith("+00:00")
    run(["branches", "unknown"], [XML], 2)
    run(branches, [XML.replace("2026-", "2099-")], 6)
    run(branches, [XML[:-15]], 6)
    run(["menu", "../other"], [], 2)
    run(menu + ["--page", "2"], [], 2)
    info = run(menu + ["--service", "women's cut"], [PAGE], 0)["meta"]
    assert info["total"] == 14 and info["returned"] == 1 and info["paging_complete"]
    assert "latest_data" not in info
    express = run(menu + ["--service", "smoothing"], [PAGE], 0)["results"]
    assert [r["service"] for r in express] == ["Express Styling: Curling, Waving, Smoothing"]
    assert run(menu + ["--service", "express"], [PAGE], 0)["results"] == express
    run(menu, [PAGE.replace("_textTitle_", "_changed_")], 6)
    run(menu + ["--service", "missing"], [PAGE], 2)
    for old, new in (("from", "up to"), ("$50.00", "$0.00"), ("POA", ""), ("Gloss", "Toner"),
                     ("</html>", ""), ("sample-west", "other"),
                     ("</html>", "<a class='next' href='?page=2'>More services</a></html>"), ("Cut &amp; Style", "New"),
                     ("_listItem_", "_unknown_"), ("salon services", "piercing services")):
        run(menu, [PAGE.replace(old, new, 1)], 6)
    run(menu, [cli.nzfetch.UnexpectedReply("HTTP 404")], 6)
    run(menu, [cli.nzfetch.FetchError("timeout")], 5)
    run(menu, [cli.nzfetch.Blocked("blocked")], 4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
    assert run(branches, [limited], 4)["error"]["retry_after"] == "20"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(ROOT)
    if report["ok"]:
        check_cli()
        report["checks"].extend(["sitemap", "service prices", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
