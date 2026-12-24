#!/usr/bin/env python3
"""Check ABS workbook selection, areas, units and failures offline."""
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


def invoke(raw, expected=0, args=("--area", "Sydney"), page=PAGE, year=2026):
    output = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page) as index, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "", "")) as download:
        clock.now.return_value = datetime(year, 12, 23)
        if isinstance(raw, Exception):
            download.side_effect = raw
        code = cli.main([*args, "--json"])
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        else:
            assert result["meta"]["source_url"].endswith("643202.xlsx")
            assert result["meta"]["latest_data"] == "2026-09"
        if raw is None:
            index.assert_not_called()
        if page != PAGE or raw is None:
            download.assert_not_called()
        return result


def check():
    raw = check_fixture()
    result = invoke(raw)
    assert result["meta"]["returned"] == 1 and result["meta"]["total"] == 15
    assert result["meta"]["preliminary"] and not result["meta"]["release_due"]
    previous = invoke(raw, args=["--quarter", "2026-06", "--area", "Rest of Vic"])
    assert previous["results"][0]["house_transfers"] == 114 and not previous["meta"]["preliminary"]
    assert invoke(raw, year=2027)["meta"]["release_due"]
    invoke(None, 2, ["--area", "NSW"])
    invoke(None, 2, ["--quarter", "2026-04"])
    invoke(raw, 2, ["--quarter", "2026-12"])
    for page in ("", PAGE + PAGE, PAGE.replace("643202", "643201"), PAGE.replace("September", "June"),
                 PAGE.replace("1/12/2026", "31/12/2026"), PAGE + "pager__item--next"):
        invoke(raw, 6, page=page)
    for before, after in [(b"Original", b"Adjusted"), (b"FLOW", b"STOCK"), (b"501.5", b"np"),
                          (b"46266", b"46174"), (b"Canberra", b"Sydney"), (b"Number</t>", b"Rate</t>"),
                          (b"B109", b"C109"), (b"BI109", b"BJ109")]:
        invoke(change(raw, before, after), 6)
    invoke(raw[:500], 6)
    invoke(cli.nzfetch.Blocked("blocked"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-property-transfers", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
