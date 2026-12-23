#!/usr/bin/env python3
"""Check ABS workbook selection, counts, units and failures offline."""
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


def invoke(raw, expected=0, args=("state", "--match", "AU"), page=PAGE, year=2026):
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
            assert result["meta"]["source_url"].endswith("8165DC01.xlsx")
            assert result["meta"]["latest_data"] == "2025-26"
        if raw is None:
            index.assert_not_called()
        if page != PAGE or raw is None:
            download.assert_not_called()
        return result


def check():
    raw = check_fixture()
    data = invoke(raw)
    national, = data["results"]
    assert national["group"] == "Australia" and national["entries"] == 460461
    assert data["meta"]["released"] == "2026-12-18" and not data["meta"]["possibly_stale"]
    assert invoke(raw, year=2027)["meta"]["possibly_stale"]
    first, = invoke(raw, args=["state", "--match", "nsw", "--year", "2022-23"])["results"]
    assert first["net_movement"] == -1124 and first["closing"] == 871069
    group, = invoke(raw, args=["industry", "--match", "health"])["results"]
    assert group["entry_percent"] == "17.4" and group["closing"] == 227702
    assert invoke(raw, args=["industry", "--match", "Unknown"])["results"][0]["exit_percent"] is None
    invoke(None, 2, ["other"])
    invoke(None, 2, ["industry", "--match", " "])
    invoke(raw, 2, ["industry", "--match", "Bogus"])
    invoke(raw, 2, ["state", "--year", "2020-21"])
    for page in ("", PAGE + PAGE, PAGE.replace("2026", "2027"), PAGE.replace("8165DC01", "8165DC02"),
                 PAGE + '<a rel="next">', PAGE.replace("18/12/2026", "27/12/2026")):
        invoke(raw, 6, page=page)
    for old, new in [(b"Entry rate", b"Exit rate"), (b"18 December", b"17 December"),
                     (b"New South Wales", b"Victoria"), (b"2023-24", b"2024-25"),
                     (b"278520", b"278522"), (b"453</v>", b"</v>"), (b"17.5</v>", b"n.a.</v>")]:
        invoke(change(raw, old, new), 6)
    invoke(raw[:-100], 6)
    invoke(cli.nzfetch.Blocked("blocked"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-business-counts", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
