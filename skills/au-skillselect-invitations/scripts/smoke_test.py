#!/usr/bin/env python3
"""Check date and duplicate handling, then read one live round."""
from contextlib import redirect_stdout
import html
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
BLOCK = (ROOT / "tests/fixtures/round.html").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixture(block, code, *args):
    content = [{"text": "Current round", "block": block}, {"text": "Nominations", "block": ""}]
    value = html.escape(json.dumps({"content": content}))
    page = f'<html><input id="example_PageSchemaHiddenField_Input" value="{value}"/></html>'
    with patch.object(cli.nzfetch, "fetch_text", return_value=page), patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        from datetime import datetime
        clock.now.return_value = datetime(2026, 12, 23)
        actual, data = invoke(*args)
        assert actual == code, data
    return data


def fixtures():
    data = fixture(BLOCK, 0)
    assert data["meta"]["table_rows"] == 7 and data["meta"]["distinct_occupations"] == 6
    assert data["meta"]["total_eois_invited"] == 20000 and data["meta"]["latest_data"] == "2026-10-15"
    rows = data["results"]
    assert rows[0]["minimum_points"] == 85 and rows[0]["tie_break_date"] == "2026-09-03"
    assert rows[1]["tie_break_date"] is None and rows[1]["tie_break_printed"] == "13/10/206"
    repeats = fixture(BLOCK, 0, "--occupation", "LABORATORY")["results"]
    assert len(repeats) == 2 and all(r["warnings"] for r in repeats)
    matches = fixture(BLOCK, 0, "--occupation", "Pathologist")["results"]
    assert matches[0]["tie_break_date"] is None and matches[0]["warnings"]
    assert matches[1]["tie_break_date"] == "2025-10-29"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture totals, repeated labels and ambiguous dates")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == data["meta"]["table_rows"] > 0
        assert data["meta"]["total_eois_invited"] > 0
        print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "occupation rows")
