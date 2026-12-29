#!/usr/bin/env python3
"""Check E1 sectors, units, pre-series blanks and date-only placeholders."""
from contextlib import redirect_stdout
from datetime import datetime
import calendar
import csv
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"


def sample():
    with (FIX / "e1.csv").open(encoding="utf-8") as f:
        rows = list(csv.reader(f))
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerows(rows[:11])
    # Keep five observations and three placeholder dates. Fill intervening quarters synthetically.
    known = {row[0]: row for row in rows[11:]}
    for year in range(1988, 2028):
        for m in (3, 6, 9, 12):
            if (year, m) < (1988, 6) or (year, m) > (2027, 6):
                continue
            label = f"{calendar.monthrange(year, m)[1]}/{m:02}/{year}"
            growth = "" if (year, m) < (1989, 6) else "1.0"
            row = [label, 4, 2, 6, 3, 1, 1, 1, 6, 12, 4, 8, "10.5", growth, 2, 3, 4, 9, 1, 2, 3, 4, 5, 15]
            writer.writerow(known.get(label, row))
    return out.getvalue()


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    source = sample()

    def test(expected, *args, text=source, failure=None, now=datetime(2026, 12, 23)):
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_text", return_value=text, side_effect=failure):
            clock.now.return_value = now
            code, data = invoke(*args)
            assert code == expected, data
            return data

    latest = test(0)
    assert latest["meta"]["latest_data"] == "2026-09-30" and latest["meta"]["published"] == "2026-12-18"
    assert not latest["meta"]["partial"] and latest["meta"]["available_quarters"] == 154
    rows = latest["results"]
    assert rows[10]["value"] == 17883 and rows[10]["unit"] == "AUD billion"
    assert rows[11]["value"] == 11574.4 and rows[11]["unit"] == "thousand dwellings"
    assert rows[12]["value"] == 1.5 and rows[12]["unit"] == "per cent year-ended"
    assert test(0, "--sector", "household")["results"] == rows[:13]
    assert test(0, "--sector", "business")["results"] == rows[13:]
    first = test(0, "--quarter", "1988-q2")
    assert first["meta"]["partial"] and first["results"][0]["value"] is None
    assert not first["results"][0]["series_started"] and first["results"][3]["value"] == 109
    assert not test(0, "--quarter", "1988-Q2", "--sector", "business")["meta"]["partial"]
    for q in ("", "1988-Q1", "2026-Q4", "2027-Q1", "2026-03"):
        test(2, "--quarter", q)
    test(2, "--sector", "bank")
    missing = test(0, text=source.replace("17883", ""))
    assert missing["meta"]["skipped"] == ["2026-Q3 BSPNSHUNW invalid or missing"]
    assert missing["results"][10]["value"] is None and missing["results"][-1]["value"] == 6292
    mismatch = test(0, text=source.replace("17883", "1788"))
    assert mismatch["meta"]["partial"] and mismatch["results"][10]["value"] is None
    assert mismatch["results"][12:] == rows[12:]
    assert test(0, text=source.replace("11574.4", "invalid"))["results"][11]["value"] is None
    early = next(row for row in source.splitlines(True) if row.startswith("30/06/2000"))
    for replacement in ("", early*2, early.replace("30/06", "29/06"), early.replace(",4,", ",", 1)):
        altered = source.replace(early, replacement)
        other = test(0, text=altered)
        assert other["meta"]["partial"] and other["results"] == rows
        test(6, "--quarter", "2000-Q2", text=altered)
    for old in ("$ billion", "Original", "BSPNSHUNW", "18-Dec-2026", "30/09/2026", "Household deposits"):
        test(6, text=source.replace(old, "unknown"))
    test(6, text=source.replace("31/12/2026", "31/12/2026,1"))
    test(6, text="")
    test(6, now=datetime(2026, 12, 17))
    stale = test(0, now=datetime(2027, 5, 1))
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"

    return stale


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture E1 sectors, units, dates and errors")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == data["meta"]["total_series"] and not data["meta"]["partial"]
        print("[PASS] live", data["meta"]["quarter"], data["meta"]["available_quarters"], "quarters")
