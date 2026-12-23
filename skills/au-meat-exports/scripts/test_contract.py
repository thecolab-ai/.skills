#!/usr/bin/env python3
"""Offline checks for the meat exports and filters."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, TODAY, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args):
    out = io.StringIO()
    with patch.object(cli, "local_date", return_value=TODAY), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_cli():
    page = SAMPLE.read_text(encoding="utf-8")
    data = invoke(page, 0)
    assert data["meta"]["latest_data"] == "2026-12-22" and not data["meta"]["over_14_days_old"]
    assert data["meta"]["total_rows"] == 14 and data["meta"]["paging_complete"]
    result = invoke(page, 0, "--area", "usa", "--product", "BEEF")
    assert result["results"] == [{"area": "USA East Coast", "kg": {"beef": 23028404}},
                                 {"area": "USA West Coast", "kg": {"beef": 4936599}}]
    assert invoke(page.replace("2026", "2025"), 0)["meta"]["over_14_days_old"]
    for args in (("--area", "unknown"), ("--area", " "), ("--product", "wool"), ("--page", "2")):
        invoke(page, 2, *args)
    for bad in ("", page[:-20], page + page, page.replace("Lamb (kg)", "Lamb (t)"),
                page.replace("2026", "2027"), page.replace("for December", "for October"),
                page.replace("Japan", "Korea"), page.replace("1396335", ""),
                page.replace("5054376", "15054376"), page.replace("149990733", "149990633"),
                page.replace("521491", "999999")):
        invoke(bad, 6)
    invoke(cli.nzfetch.Blocked("blocked"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    check_cli()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
