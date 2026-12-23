#!/usr/bin/env python3
"""Exercise the CLI against a trimmed widget with synthetic rule content."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(source, code, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]) as fetch, redirect_stdout(out):
        assert cli.main(["current", *args, "--json"]) == code, out.getvalue()
        assert fetch.call_count == (0 if code == 2 else 1)
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_cli():
    page = SAMPLE.read_text(encoding="utf-8")
    data = invoke(page, 0, "--city", "  lower HUTT ")
    assert data["meta"]["total_councils"] == 4 and data["meta"]["returned"] == 1
    assert data["results"][0]["council"] == "Hutt City Council"
    assert data["meta"]["source_date"] is None and data["meta"]["paging_complete"]
    for unknown in ("", "Hutt", "Wairarapa"):
        invoke(page, 2, "--city", unknown)
    for broken in ("", page.split("detail-modal-backdrop")[0], page + '<a rel="next">',
                   page.replace("Porirua", "Wellington"), page.replace("area-title", "name"),
                   page.replace("level--1", "level--2", 1), page.replace("level--1", "level--5"),
                   page.replace("Sample 1", ""), page.replace("<p>Third paragraph.</p>", ""),
                   page.replace("content--level-1", "content--level-2"), page + page):
        invoke(broken, 6)
    invoke(cli.nzfetch.Blocked("blocked"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4)
    assert limited["error"]["retry_after"] == "45"


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    check_cli()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
