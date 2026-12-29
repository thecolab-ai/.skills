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
BLOCK = (ROOT / "tests/fixtures/postcodes.html").read_text(encoding="utf-8")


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
    assert data["meta"]["latest_data"] == "2026-10-07"
    assert data["meta"]["total_rows"] == data["meta"]["returned"] == 20
    assert data["meta"]["paging_complete"]
    rows = fixture(BLOCK, 0, "--state", "Western Australia")["results"]
    assert rows[1]["postcodes"].startswith("All postcodes in Western Australia not mentioned")
    assert [r["category"] for r in rows] == [2, 3]
    assert fixture(BLOCK, 0, "--state", "nt")["results"][0]["postcodes"] == "None"
    for postcode in ("4019", "4021", "4022"):
        row, = fixture(BLOCK, 0, "--postcode", postcode, "--state", "QLD")["results"]
        assert row["matched_range"] == "4019 to 4022*" and "5 March 2022" in row["exception"]
    for postcode, starred in (("4516", True), ("4517", False), ("4207", False)):
        row, = fixture(BLOCK, 0, "--postcode", postcode)["results"]
        assert row["matched_range"].endswith("*") == starred
        assert bool(row["exception"]) == starred, (postcode, row["exception"])
    state = fixture(BLOCK, 0, "--state", "QLD")["results"]
    assert state[0]["exception"] and state[1]["exception"] is None
    row, = fixture(BLOCK, 0, "--postcode", "4507")["results"]
    assert row["matched_range"] == "4507" and row["category"] == 3 and row["exception"] is None


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture ranges, state rules and exceptions")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == data["meta"]["total_rows"] > 0
        print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "postcode rows")
