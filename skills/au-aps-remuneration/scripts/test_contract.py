#!/usr/bin/env python3
"""Check discovery, worksheet identity, filtering and per-component errors."""
from contextlib import redirect_stdout
import io
import json
import re
from unittest.mock import patch

from smoke_test import cli, fixture, INDEX, REPORT, APPENDIX, ROOT, ROWS, sample
from contract_test import run_contract_test


def invoke(code, *args, html=None, blob=None):
    if blob is None:
        blob = sample()
    output = io.StringIO()
    with patch.object(cli, "LEVELS", list(ROWS)), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=html or [INDEX, REPORT, APPENDIX]), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[(blob, "", "")]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code, output.getvalue()
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"].startswith(cli.BASE) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check():
    fixture()
    data = invoke(0)
    assert data["meta"]["latest_data"] == "2025-12-31" and data["meta"]["published"] == "2026-08-07"
    assert data["meta"]["returned"] == 2 and data["meta"]["total_components"] == 10
    assert invoke(0, "--level", "aps6")["results"][0]["median"] == 108092
    assert invoke(0, "--component", "vehicle")["results"][0]["minimum"] is None
    assert len(invoke(0, "--component", "all")["results"]) == 10
    for args in (["--level", "unknown"], ["--component", "absent"], ["--component", ""], ["--page", "2"]):
        invoke(2, *args)
    for html in ([""], [INDEX, REPORT.replace("2026", "2099")], [INDEX, REPORT, APPENDIX * 2],
                 [INDEX, REPORT, APPENDIX.replace("2025", "2024")]):
        invoke(6, html=html)
    invoke(6, blob=b"broken")
    for edit in (lambda s: s.replace("108092", "9999999"),
                 lambda s: s.replace('r="F5"', 'r="D5"'),
                 lambda s: s.replace('r="5"', 'r="5" hidden="1"'),
                 lambda s: re.sub(r'<row r="5">.*?</row>', "", s)):
        bad = sample(edit)
        result = invoke(0, blob=bad)
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        assert result["meta"]["returned"] == 1 and "APS 6" in result["meta"]["skipped"][0]
        assert invoke(2, "--level", "APS6", blob=bad)["meta"]["partial"]
    wrong = sample(lambda s: s.replace('r="F4"', 'r="L4"'))
    assert invoke(0, blob=wrong)["meta"]["returned"] == 1
    invoke(4, html=[cli.nzfetch.Blocked("403")])
    assert invoke(4, html=[cli.nzfetch.RateLimited("HTTP 429", retry_after="35")])["error"]["retry_after"] == "35"
    invoke(5, html=[cli.nzfetch.FetchError("timeout")])


if __name__ == "__main__":
    check()
    raise SystemExit(run_contract_test(ROOT))
