#!/usr/bin/env python3
"""Offline Intercity platform workbook and failure tests."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures, workbook

ROWS = json.loads(SAMPLE.read_text())
RAW = workbook(ROWS)


def invoke(code, *argv, raw=RAW, size=None, stamp="20260629", failure=None):
    url = cli.BASE + "intercity-train-platforms_" + stamp + ".xlsx"
    resource = dict(url=url, size=len(raw) if size is None else size, format="XLSX", name="Intercity Train Platforms")
    result = dict(name="intercity-trains-short-platforms", resources=[resource])
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", return_value=dict(success=True, result=result), side_effect=failure), \
         patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "application/zip", url)), redirect_stdout(out):
        assert cli.main([*argv, "--json"]) == code, out.getvalue()[:300]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    else:
        assert data["meta"]["source_url"] == url and "unknown" in data["meta"]["note"]
    return data


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    result = invoke(0, "wondabyne station", "--set-type", "d", "--cars", "10")
    assert result["meta"]["returned"] == 2 and result["meta"]["latest_data"] == "2026-06-29"
    assert result["results"][0]["cars_off_platform"] == 9
    for args in (["absent"], ["Sandgate", "--cars", "99"], ["Sandgate", "--set-type", "Z"],
                 ["Wondabyne", "--platform", "8"]):
        invoke(2, *args)
    invoke(6, "Sandgate", raw=RAW[:-20])
    invoke(6, "Sandgate", size=len(RAW)+1)
    invoke(6, "Sandgate", stamp="29991231")
    invoke(6, "Sandgate", raw=workbook(ROWS[:1]))
    invoke(6, "Sandgate", raw=workbook(ROWS + [ROWS[1]]))
    for row, col, value in [(0, 3, "Changed"), (1, 7, "Wrong"), (1, 9, "42"), (1, 6, "")]:
        changed = json.loads(SAMPLE.read_text())
        changed[row][col] = value
        invoke(6, "Sandgate", raw=workbook(changed))
    invoke(4, "Sandgate", failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, "Sandgate", failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, "Sandgate", failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="45"))
    assert limited["error"]["retry_after"] == "45"
    print(json.dumps(audit))
