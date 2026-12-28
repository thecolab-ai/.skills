#!/usr/bin/env python3
"""Exercise the sample and check a live ARENA catalogue search."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli

FILE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
PAGES = json.loads(FILE.read_text(encoding="utf-8"))


def invoke(term, pages=PAGES, code=0, year=2026, redirect=None):
    replies = iter(pages)

    def response(url, **kwargs):
        body = next(replies)
        if isinstance(body, Exception):
            raise body
        return json.dumps(body).encode(), "application/json", redirect(url) if redirect else url

    with patch.object(cli, "SIZE", 2), patch.object(cli.nzfetch, "fetch_bytes", side_effect=response) as fetch:
        args = [term] if isinstance(term, str) else term
        data = cli.lookup([*args, "--json"], datetime(year, 12, 23, tzinfo=timezone.utc))
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    for i, call in enumerate(fetch.call_args_list[1:], 1):
        assert call.args[0].endswith(f"&page={i}")
    return data


def fixtures():
    data = invoke("GRIDzync")
    m = data["meta"]
    assert m["pages"] == 2 and m["paging_complete"] and not m["partial"]
    assert m["returned"] == 1 and m["total"] == 3 and m["latest_data"] == "2026-12-16T04:26:18Z"
    row, = data["results"]
    assert row["arena_funding_aud"] == "952706" and row["end_date"] is None
    assert row["lead"] == "GridZync Pty Ltd" and row["start_date"] == "2026-02-13"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: second page, amounts, labels and dates")
    data = cli.lookup(["solar"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert data["results"] and data["meta"]["paging_complete"], data.get("error")
        print("[PASS] live", data["meta"])
