#!/usr/bin/env python3
"""Check synthetic search pages and all live GrantsNT listings."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGES = json.loads((ROOT / "source-sample.json").read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 23, tzinfo=cli.ACST)


def response(page, final=cli.SEARCH):
    if isinstance(page, Exception):
        return page
    return json.dumps(page).encode(), "application/json", final


def invoke(*args, pages=PAGES, code=0, final=cli.SEARCH):
    replies = [response(page, final) for page in pages]
    with patch.object(cli, "PAGE_SIZE", 2), patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies) as fetch:
        data = cli.lookup(list(args) + ["--json"], NOW)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    else:
        assert [json.loads(c.kwargs["data"])["page"] for c in fetch.call_args_list] == [1, 2]
    return data


def fixtures():
    data = invoke()
    m = data["meta"]
    assert m["returned"] == m["total"] == 3 and m["pages"] == 2 and m["paging_complete"] and not m["partial"]
    first, second, third = data["results"]
    assert first["opens"] == "2027-01-06T06:00:00+09:30" and first["closes"] == "2027-01-31T23:59:00+09:30"
    assert first["advertised_max_aud"] == 123.45 and "future" in first["warnings"][0]
    assert "passed" in second["warnings"][0] and second["closes"] == "2024-06-30T17:00:00+09:30"
    assert second["advertised_max_aud"] is None and "9876" not in json.dumps(data)
    assert third["advertised_max_aud"] is None and third["url"].endswith("/12") and not third["warnings"]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: ACST, date warnings and advertised amounts")
    data = cli.lookup([])
    if "error" in data and data["error"]["code"] in (4, 5):
        print("[SKIP] live", data["error"])
    else:
        assert "error" not in data, data
        m = data["meta"]
        print("[PASS] live", m["returned"], "of", m["total"], "across", m["pages"], "pages. Skipped", m["skipped"])
