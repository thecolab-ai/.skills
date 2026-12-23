#!/usr/bin/env python3
"""Check APRA workbook selection, rates, units and failures offline."""
import io
import json
import zipfile
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, check_fixture


def change(raw, old, new):
    data = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as source, zipfile.ZipFile(data, "w") as target:
        for name in source.namelist():
            target.writestr(name, source.read(name).replace(old, new))
    assert old in raw
    return data.getvalue()


def invoke(raw, expected=0, query="AustralianSuper", page=PAGE, year=2026):
    output = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page) as index, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "", "")) as download:
        clock.now.return_value = datetime(year, 12, 23)
        if isinstance(raw, Exception):
            download.side_effect = raw
        code = cli.main([query, "--json"])
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        else:
            assert result["meta"]["source_url"].endswith("MySuper.xlsx")
            assert result["meta"]["latest_data"] == "2026-06-30"
        if not query.strip():
            index.assert_not_called()
        if page != PAGE or not query.strip():
            download.assert_not_called()
        return result


def check():
    raw = check_fixture()
    result = invoke(raw)
    assert result["meta"]["total"] == 4 and result["meta"]["returned"] == 1
    assert not result["meta"]["older_than_400_days"] and invoke(raw, year=2028)["meta"]["older_than_400_days"]
    assert invoke(raw, query="FIRSTchoice")["meta"]["returned"] == 2
    assert invoke(raw, query="2005-2009")["results"][0]["net_return_percent_pa"]["3"] == "14.26"
    invoke(raw, 2, "ZZZ missing")
    invoke(raw, 2, " ")
    for page in ("", PAGE + PAGE, PAGE.replace("2026", "2029"), PAGE.replace("MySuper.xlsx", "Other.xlsx")):
        invoke(raw, 6, page=page)
    invoke(raw[:100], 6)
    for old, new in [(b"$50,000", b"$10,000"), (b"June 2026", b"June 2025"), (b"0.1426", b"NaN"),
                     (b"1.003", b"1.004"), (b"Lifecycle stage", b"Stage"), (b"gross of tax", b"net of tax"),
                     (b"1.4E-3", b"1.4")]:
        invoke(change(raw, old, new), 6)
    invoke(change(raw, b'r="7"', b'r="8"'), 6)
    invoke(cli.nzfetch.Blocked("refused"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    assert invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="60"), 4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["MySuper workbook", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
