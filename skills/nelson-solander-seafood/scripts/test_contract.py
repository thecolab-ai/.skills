#!/usr/bin/env python3
"""Offline Solander grid and CLI tests."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args, category="fresh-fish"):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch, redirect_stdout(out):
        assert cli.main([category, *args, "--json"]) == code, out.getvalue()
    if fetch.called:
        assert fetch.call_args.kwargs["allowed_hosts"] == {cli.HOST}
        assert fetch.call_args.args[0] == cli.url(category)
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.url("fresh-fish")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    check_fixture()
    full = invoke(SAMPLE, 0)
    assert full["meta"]["total"] == 2 and full["meta"]["paging_complete"]
    assert full["meta"]["data_date"] is None
    assert invoke(SAMPLE, 0, "--search", "fillets")["meta"]["returned"] == 1
    assert invoke(SAMPLE, 0, "--search", "missing")["results"] == []
    invoke(None, 2, "--search", " ")
    invoke(None, 2, category="unknown")
    for page in ("", SAMPLE[:-15], SAMPLE.replace("fresh-fish", "other"),
                 SAMPLE.replace("2</span> Items", "1 of 2</span>"),
                 SAMPLE.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(page, 6)
    for old, new in (("$10.50", "$11.50"), ("$10.50", ""), ("$10.50", "<del>$10.50</del>"),
                     ("oldPrice", "newPrice"), ("stock unavailable", "changed"),
                     ("Special Price", "Unit price"), ("/example", "/bad?link")):
        data = invoke(SAMPLE.replace(old, new), 0)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["results"] == full["results"][1:]
    meta = invoke(SAMPLE.replace("2</span> Items", "3</span> Items"), 0)["meta"]
    assert meta["partial"] and not meta["paging_complete"]
    invoke(cli.nzfetch.Blocked("403"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = invoke(cli.nzfetch.RateLimited("429", retry_after="60"), 4)
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    checks()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
