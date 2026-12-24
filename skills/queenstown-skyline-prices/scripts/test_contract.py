#!/usr/bin/env python3
"""Offline filters, language labels, price changes and network failures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(code=0, *args, page=SAMPLE):
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
        result = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert result == code and "status" not in data, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    check_fixture()
    data = invoke(0, "luge", "--find", "FAMILY")
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1 and data["meta"]["paging_complete"]
    assert data["results"][0]["package"].endswith("each") and data["meta"]["currency"] == "NZD"
    chinese = ('<p>Gondola +</p><h4 class="a_packageTitle">观星</h4>'
               '<p class="a_packageDescription">语言：普通话</p>成人50NZD | 儿童30NZD BOOK NOW')
    assert cli.card(chinese, "stargazing")["prices_nzd"] == {"成人": "50", "儿童": "30"}
    invoke(2, "wrong")
    invoke(2, "luge", "--find", "unknown")
    invoke(2, "luge", "--find", " ")
    invoke(6, "dining")
    invoke(6, "luge", page="")
    for old, new in (("$50.50", "$50.501"), (" | Child $30", ""), ("Family of 3", "Family of 4"),
                     ("Gondola", ""), ("Pre-Schooler", ""), ("unavailable", "available"),
                     ("3 Luge Rides", "Upgrade"), ("packageTitle", "name"), ("&nbsp;", "Paused"),
                     ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>'), ("</a>", "")):
        assert old in SAMPLE
        invoke(6, "luge", page=SAMPLE.replace(old, new, 1))
    invoke(4, "luge", page=cli.nzfetch.Blocked("403"))
    invoke(5, "luge", page=cli.nzfetch.FetchError("timeout"))
    data = invoke(4, "luge", page=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert data["error"]["retry_after"] == "60"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("family prices, restrictions, language, truncated packages and outages")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
