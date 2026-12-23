#!/usr/bin/env python3
"""Check film card counts, optional years and cast and crew labels offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
PAGE = (FIX / "detail.html").read_text(encoding="utf-8")
SEARCH = (FIX / "source-sample.json").read_text(encoding="utf-8")
LAST = ("search", "love", "--page", "10")
SHOW = ("show", "whale-rider")


def invoke(code, response, *args):
    method = "fetch_json" if args[0] == "search" else "fetch_text"
    with patch.object(cli.nzfetch, method) as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = json.loads(response) if method == "fetch_json" else response
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, SEARCH, *LAST)
    assert data["meta"]["paging_complete"] and data["meta"]["partial"]
    assert data["meta"]["total"] == 181 and data["meta"]["source_url"].endswith("pg=10")
    assert data["results"][0]["production_year"] == "1998"
    assert invoke(0, SEARCH.replace('"1998"', "null"), *LAST)["results"][0]["production_year"] is None
    record, = invoke(0, PAGE, *SHOW)["results"]
    assert record["runtime"] == "101.00 minutes"
    assert record["credits"]["Cast"][0]["role"] == "Sample role"
    assert record["credits"]["Crew"][0]["role"] == "Editor"


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    invoke(2, PAGE, "show", "../invalid")
    invoke(2, SEARCH, "search", "  ")
    invoke(2, SEARCH, "search", "--page", "0")
    invoke(6, PAGE, "show", "wrong")
    invoke(6, SEARCH, "search", "love", "--page", "2")
    empty = '{"data":[],"meta":{"pagination":{"total":0,"total_pages":0}}}'
    invoke(2, empty, "search", "missing")
    for old, new in (("pg=9", "pg=7"), ("productionYear", "year"), ("181", "182"),
                     ("false", "0"), ("love", "other"), ("www.nzfilm.co.nz", "other")):
        invoke(6, SEARCH.replace(old, new), *LAST)
    for old, new in (("dateModified", "updated"), ("2025-", "2099-"), ("</html>", ""),
                     ("sub-text", "missing"), ("body-big", "changed"), ("datum", "value")):
        invoke(6, PAGE.replace(old, new, 1), *SHOW)
    invoke(4, cli.nzfetch.Blocked("403"), *SHOW)
    invoke(5, cli.nzfetch.FetchError("unavailable"), *LAST)
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), *LAST)
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] film pages, credits, role labels, dates, schema and errors")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
