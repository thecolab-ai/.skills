#!/usr/bin/env python3
"""Check the trimmed table and read one live page."""
from contextlib import redirect_stdout
from datetime import datetime
import html
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
BLOCK = (ROOT / "tests/fixtures/occupations.json").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def page(raw):
    return (f'<html><input id="example_PageJSONDataHiddenField_Input" value="{html.escape(raw)}" />'
            f'<a href="{cli.LAW_PATH}">legislative instrument</a>'
            '<span id="pageModified" class="hide">6/08/2025 13:33</span></html>')


def fixture(page, code, *args, now=datetime(2026, 12, 23), final=cli.URL + "/"):
    reply = (page.encode(), "text/html", final)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = now
        actual, data = invoke(*args)
        assert actual == code, data
    return data


def fixtures():
    data = fixture(page(BLOCK), 0)
    assert data["meta"]["latest_data"] == "2025-08-06"
    assert data["meta"]["total_rows"] == data["meta"]["returned"] == 6 and data["meta"]["paging_complete"]
    rows = data["results"]
    assert rows[0]["assessing_authorities"] == ["CAANZ", "CPAA", "IPA"]
    assert rows[1]["occupation_lists"] == ["RSMS ROL"]
    assert rows[1]["assessing_authorities"] is None and rows[1]["warnings"]
    assert rows[4]["warnings"] and [c["edition"] for c in rows[4]["anzsco"]] == ["2022", "2022"]
    for code in ("362511", "362212"):
        result = fixture(page(BLOCK), 0, "--occupation", "ARBOR", "--code", code)
        assert result["results"] == [rows[2]] and rows[2]["occupation"] == "Arborist"
    assert rows[5]["assessing_authorities"] == ["ACS"]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture editions and assessing authorities")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == data["meta"]["total_rows"] > 0
        print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "occupations")
