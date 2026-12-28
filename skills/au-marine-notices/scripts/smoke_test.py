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
BLOCK = (ROOT / "tests/fixtures/index.html").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixture(page, code, *args, now=datetime(2026, 12, 23)):
    with patch.object(cli, "fetch_text", return_value=page), patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = now
        actual, data = invoke(*args)
        assert actual == code, data
    return data


def fixtures():
    data = fixture(BLOCK, 0)
    assert data["meta"]["latest_data"] == "2026-12-01"
    assert data["meta"]["total_notices"] == data["meta"]["returned"] == 8
    assert data["meta"]["paging_complete"]
    assert data["meta"]["listing_counts"] == {"current": 4, "recently-cancelled": 4}
    rows = data["results"]
    assert rows[0]["number"] == "2026/03" and rows[0]["pdf_url"].endswith("2026-03.pdf")
    assert rows[0]["html_url"].endswith("202603-reporting-onboard-mlc-complaints-amsa")
    assert rows[4]["listing"] == "recently-cancelled" and rows[4]["title"] == "Sanctions"
    assert all(rows[4][k] is None for k in ("category", "pdf_url", "html_url"))
    assert fixture(BLOCK, 0, "--number", "2025/01")["results"] == [rows[4]]
    assert fixture(BLOCK, 0, "--search", "HEALTH", "--listing", "current")["results"] == rows[:2]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture listings, numbers and links")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["total_notices"] > 0
        print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "notices, skipped",
              data["meta"]["skipped_count"])
