#!/usr/bin/env python3
"""Check APRA workbook selection, amounts, units and failures offline."""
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
            target.writestr(name, source.read(name).replace(old, new, 1))
    assert old in raw
    return data.getvalue()


def invoke(raw, expected=0, query="Commonwealth Bank", page=PAGE, year=2026):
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
            assert result["meta"]["source_url"].endswith("2026_1.xlsx")
            assert result["meta"]["latest_data"] == "2026-10"
        if not query.strip():
            index.assert_not_called()
        if page != PAGE or not query.strip():
            download.assert_not_called()
        return result


def check():
    raw = check_fixture()
    result = invoke(raw)
    assert result["meta"]["total"] == 3 and result["meta"]["returned"] == 1
    assert not result["meta"]["release_due"] and invoke(raw, year=2027)["meta"]["release_due"]
    assert invoke(raw, query="BANK")["meta"]["returned"] == 3
    assert invoke(raw, query="macquarie")["results"][0]["deposits"]["Households"] == "123021.1"
    invoke(raw, 2, "ZZZ missing")
    invoke(raw, 2, " ")
    for page in ("", PAGE + PAGE, PAGE.replace("2026", "2029"), PAGE.replace("_1.xlsx", "_1.csv"),
                 PAGE.replace("November 2026 edition", "March 2023 edition"), PAGE + '<a rel="next">Next</a>',
                 PAGE + "<link href='/statistics/2' rel=next>", PAGE + '<a href="/statistics/2">Next</a>'):
        invoke(raw, 6, page=page)
    invoke(raw[:100], 6)
    for old, new in [(b"$ million", b"$ billion"), (b"October 2026", b"October 2025"), (b"478824.1", b""),
                     (b"Macquarie", b"Other"), (b"336809.7", b"1000"), (b"Credit cards", b"Cards"),
                     (b"Total</t>", b"End</t>"), (b"957370.8", b"NaN"), (b'r="7"', b'r="8"')]:
        invoke(change(raw, old, new), 6)
    invoke(cli.nzfetch.Blocked("refused"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    assert invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="60"), 4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["ADI workbook", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
