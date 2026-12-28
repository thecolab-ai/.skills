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
BLOCK = (ROOT / "tests/fixtures/fees.html").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixture(page, code, *args, final=cli.URL, now=datetime(2026, 12, 23)):
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final)), \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = now
        actual, data = invoke(*args)
        assert actual == code, data
    return data


def fixtures():
    data = fixture(BLOCK, 0)
    assert data["meta"]["latest_data"] == "2026-01-01"
    assert data["meta"]["total_documents"] == data["meta"]["returned"] == 9
    assert data["meta"]["paging_complete"]
    rows = data["results"]
    assert rows[0]["published_total"]["nzd"] == 744
    assert rows[1]["overseas_surcharge"]["aud"] == 92
    assert rows[1]["published_total"]["nzd"] == 626 and rows[2]["published_total"]["nzd"] == 372
    assert rows[3]["overseas_surcharge"]["aud"] == 189
    assert rows[4]["published_total"] is None and "2 years" in rows[4]["fee"]["label"]
    assert rows[6]["fee"]["aud"] == 112 and rows[6]["fee"]["nzd"] == 137
    assert fixture(BLOCK, 0, "--document", "emergency")["results"] == [rows[5]]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture currencies, age bands and totals")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == data["meta"]["total_documents"] > 0
        print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "documents")
