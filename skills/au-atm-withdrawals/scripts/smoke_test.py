#!/usr/bin/env python3
"""Check historical blanks, latest month and live ATM download."""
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
    # Real headers and six observations. Fill intervening months synthetically.
    with (FIX / "c4.1.csv").open(encoding="utf-8") as f:
        rows = list(csv.reader(f))
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerows(rows[:9])
    known = {row[0]: row for row in rows[9:]}
    for year in range(int(cli.FIRST[:4]), 2027):
        for m in range(1, 13):
            period = f"{year}-{m:02}"
            if not cli.FIRST <= period <= "2026-10":
                continue
            label = f"{calendar.monthrange(year, m)[1]}/{m:02}/{year}"
            row = [label] + [""] * (cli.width(period)-1)
            for key, start in zip(cli.IDS, cli.START):
                if period >= start:
                    row[rows[8].index(key)] = "1.0"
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
    assert latest["meta"]["latest_data"] == "2026-10-31" and latest["meta"]["published"] == "2026-12-07"
    assert not latest["meta"]["partial"] and latest["meta"]["paging_complete"]
    assert latest["meta"]["available_months"] == 390
    assert latest["results"][12]["unit"] == "thousand withdrawals" and latest["results"][12]["value"] == 28720.9
    assert latest["results"][13]["value"] == 9735.9 and latest["results"][13]["unit"] == "AUD million"
    assert latest["results"][-1]["value"] == 2505.4
    for month, count in (("1994-05", 2), ("2002-01", 4), ("2003-01", 8), ("2008-03", 14), ("2018-05", 16)):
        assert len(test(0, "--month", month)["results"]) == count
    for month in ("", "1994-04", "2026-13", "2026-11", "2026-1"):
        test(2, "--month", month)
    missing = test(0, text=source.replace("9735.9", ""))
    assert missing["meta"]["partial"] and missing["meta"]["skipped"][0]["series_id"] == "CACWTAWV"
    assert missing["results"][13]["value"] is None and missing["results"][14]["value"] == 9697.5
    assert test(0, text=source.replace("9735.9", "0.0"))["results"][13]["value"] == 0
    early = next(row for row in source.splitlines(True) if row.startswith("31/01/2002"))
    for replacement in ("", early*2, early.replace("31/01/2002", "30/01/2002"),
                        early.replace("31/01/2002", "unknown"), early.replace("54218.7,", "")):
        bad = source.replace(early, replacement)
        other = test(0, text=bad)
        if "30/01/2002" in replacement:
            assert other["meta"]["skipped_count"] == 1 and other["meta"]["skipped"][0]["month"] == "2002-01"
        assert other["meta"]["partial"] and other["results"] == latest["results"]
        test(6, "--month", "2002-01", text=bad)
    for old in ("million", "Original", "CACWAOV", "07-Dec-2026", "31/10/2026", "Number of domestic"):
        assert old in source
        test(6, text=source.replace(old, "unknown", 1))
    for text in ("", "<html>blocked</html>", source.split("31/10/2026")[0], source.replace("28720.9,", "")):
        test(6, text=text)
    test(6, text=source.replace("31/10/2026", "30/10/2026"))
    test(6, now=datetime(2026, 12, 6))
    stale = test(0, now=datetime(2027, 2, 1))
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"

    return stale


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture monthly ATM values, dates and errors")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == data["meta"]["total_series"] and not data["meta"]["partial"]
        print("[PASS] live", data["meta"]["month"], data["meta"]["available_months"], "months")
