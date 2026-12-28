#!/usr/bin/env python3
"""Check the trimmed table and read one live page."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
BLOCK = (ROOT / "tests/fixtures/caps.html").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixture(page, code, *args, now=datetime(2026, 12, 23), final=cli.URL + "/"):
    reply = (page.encode(), "text/html", final)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = now
        actual, data = invoke(*args)
        assert actual == code, data
    return data


def fixtures():
    data = fixture(BLOCK, 0)
    assert data["meta"]["latest_data"] == "2026-12-04"
    assert data["meta"]["total_countries"] == data["meta"]["returned"] == 5
    assert data["meta"]["paging_complete"] and "48 hours" in data["meta"]["warning"]
    rows = data["results"]
    assert rows[0]["annual_grant_cap"] == 3400 and rows[0]["ballot_url"] is None
    assert rows[1]["country"] == "Brazil" and rows[1]["application_cap_status"] == "paused"
    assert rows[2]["annual_grant_cap"] == 1000 and rows[2]["ballot_url"].endswith(cli.BALLOT)
    assert rows[-1]["country"] == "Vietnam" and rows[-1]["annual_grant_cap"] == 1500
    assert fixture(BLOCK, 0, "--country", "  TÜRKİYE ")["results"] == [rows[3]]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture caps, labels and ballot links")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == data["meta"]["total_countries"] > 0
        print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "countries")
