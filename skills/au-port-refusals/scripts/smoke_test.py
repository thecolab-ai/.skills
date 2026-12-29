#!/usr/bin/env python3
"""Check the trimmed directions and read one live page."""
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
    meta = data["meta"]
    rows = data["results"]
    assert meta["latest_data"] == "2026-12-11" and meta["paging_complete"]
    assert not meta["partial"] and meta["returned"] == meta["total_directions"] == 6
    assert rows[0]["name"] == "Wooyang Venus" and rows[0]["flag"] == "Marshall Islands"
    assert rows[0]["issued"] == "2026-10-31" and rows[0]["expiry"] == "2027-01-29"
    assert rows[1]["reason"] is None
    assert "further 6 months ending on 7 January 2023" in rows[2]["period"]
    assert fixture(BLOCK, 0, "--name", "BaRkly")["results"] == rows[2:3]
    assert fixture(BLOCK, 0, "--imo", "9313620")["results"] == rows[-2:]
    assert rows[-1]["issued"] == "2015-09-15" and rows[-2]["issued"] == "2016-01-29"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture directions")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        meta = data["meta"]
        assert len(data["results"]) + meta["skipped_count"] == meta["total_directions"] > 0
        print("[PASS] live", meta["latest_data"], meta["returned"], "directions, skipped", meta["skipped_count"])
