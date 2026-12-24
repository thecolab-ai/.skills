#!/usr/bin/env python3
"""Check page identities, coverage, display markup and errors offline."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from smoke_test import PAGE, URL, ROOT, fixture
from contract_test import audit_skill


def check(args, response, code=0):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[response]), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def scenarios():
    for doc in ("SKILL.md", "references/source-notes.md"):
        assert "Crawl-delay: 10" in (ROOT / doc).read_text()
    fixture()
    args = ["offers"]
    only = check(args + ["--query", "pencil"], PAGE)
    assert only["meta"]["returned"] == 1 and only["meta"]["total"] == 2
    with patch.object(cli, "SIZE", 2):
        more = PAGE.replace("of <!-- -->2", "of <!-- -->4")
        assert check(args, more)["meta"]["next_page"] == 2
        second = more.replace(URL, URL + "?p=2")
        last = check(args + ["--page", "2"], second)["meta"]
        assert last["paging_complete"] and last["partial"] and last["next_page"] is None
        check(args + ["--page", "2"], more, 6)
    check(["unknown"], None, 2)
    check(args + ["--page", "0"], None, 2)
    check(args + ["--query", "absent"], PAGE, 2)
    for old, new in (("$39", "NZ$39"), ("line-through", "other"), ("$53.06", ""),
                     ("powder.html", "pencil.html"), ("<h5>", "<h4>"), ("pencil.html", "bad")):
        bad = PAGE.replace(old, new, 1)
        result = check(args, bad)
        meta = result["meta"]
        assert meta["returned"] == meta["skipped_count"] == 1 and meta["partial"]
        assert "card " in meta["warning"] and meta["on_page"] == 2
    assert "Skipped" in check(args + ["--query", "powder"], PAGE.replace("$53.06", ""), 2)["error"]["message"]
    assert check(args + ["--query", "sample  pencil"], PAGE.replace("Sample", "Sámple"))["meta"]["returned"] == 1
    for old, new in (("</html>", ""), ("<h5>", "<h4>"), ("card-2", "card-1"),
                     ("of <!-- -->2", "of <!-- -->5")):
        check(args, PAGE.replace(old, new), 6)
    check(args, "", 6)
    check(args, cli.nzfetch.UnexpectedReply("HTTP 404"), 6)
    check(args, cli.nzfetch.Blocked("403"), 4)
    check(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert check(args, limited, 4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    if report["ok"]:
        scenarios()
        report["checks"].append("display prices, RRP, page coverage, failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
