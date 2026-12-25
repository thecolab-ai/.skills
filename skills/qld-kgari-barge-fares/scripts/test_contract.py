#!/usr/bin/env python3
"""Offline Mantaray fare and failure checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixture
from contract_test import audit_skill


def probe(expected, page, mode="return", failure=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        code = cli.main([*mode.split(), "--json"])
    result = json.loads(out.getvalue())
    assert code == expected, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    page = fixture()
    found = probe(0, page)
    assert found["meta"]["total"] == 14 and len(found["results"]) == 7
    assert found["meta"]["currency_assumed"] and found["meta"]["effective_date"] is None
    assert all(x["ticket"] == "Return" and x["gst_included"] for x in found["results"])
    assert probe(0, page, "one-way")["results"][-1]["price"] == "7.50"
    probe(2, page, "unknown")
    probe(6, "")
    for old, new in (("</html>", ""), ("inc. GST", "ex GST"), ("Example 1", "Example 2"),
                     ("Example 1", "Example 8"), ("$3", "$0"), ("1.50", "1.5"),
                     ("<li class=", "<div class="), ("(Return)", "(One Way)"),
                     ("(Return)</h2>", "(Return) - residents only</h2>"),
                     ("<html>", '<html><a rel="next">'),
                     ("</html>", '<a href="/two"><span>Next</span></a></html>')):
        assert old in page
        probe(6, page.replace(old, new, 1))
    probe(4, page, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, page, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, page, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
