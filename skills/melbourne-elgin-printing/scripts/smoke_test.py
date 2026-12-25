#!/usr/bin/env python3
"""Check one reduced price grid and the live rate sheet."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

GRID = (Path(__file__).resolve().parents[1] / "tests/fixtures/colour.html").read_text()
PAGE = (f'<html><link rel="canonical" href="{cli.URL}" />'
        '<meta property="article:modified_time" content="2026-03-25T16:11:25+11:00" />' + GRID + '</html>')


def run(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main([*args, "--json"])
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.URL
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["publisher"]
    if code:
        assert doc["results"] == [] and doc["error"]["code"] == code
    return code, doc


def fixture_checks():
    with patch.object(cli, "SECTIONS", {"colour": cli.SECTIONS["colour"]}), \
            patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run("--section", "colour")
    assert not code and doc["meta"]["latest_data"] == "2026-03-25T16:11:25+11:00"
    section, = doc["results"]
    assert section["rows"][0]["rates"] == {"A4": "66c", "A3": "$1.32"}
    assert "3000+" in section["warnings"][0] and "+GST" in section["conditions"]
    assert section["rows"][-1]["rates"]["A4"] == "25c"


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture colour rates and overlap")
    code, doc = run()
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    elif code:
        print("[FAIL] live", doc["error"]["message"])
        raise SystemExit(1)
    else:
        print("[PASS] live", len(doc["results"]), "sections", doc["meta"]["returned_rows"], "rows")
