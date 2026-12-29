#!/usr/bin/env python3
"""Check RBA official reserve holdings."""
from contextlib import redirect_stdout
from datetime import datetime
import csv
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"


def sample():
    with (FIX / "a4.csv").open(encoding="utf-8") as f:
        rows = list(csv.reader(f))
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerows(rows[:9])
    known = {row[0]: row for row in rows[9:]}
    for year in range(1969, 2027):
        for m in range(1, 13):
            period = f"{year}-{m:02}"
            if not cli.FIRST <= period <= "2026-11":
                continue
            day = cli.end_date(datetime(year, m, 1).date()).strftime("%d/%m/%Y")
            example = rows[9 if period < cli.USD_START else 10]
            writer.writerow(known.get(day, [day] + example[1:]))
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
    m = latest["meta"]
    assert m["returned"] == 5 and not m["partial"] and m["available_months"] == 689
    assert m["latest_data"] == "2026-11-30" and m["published"] == "2026-12-17"
    assert [r["millions"] for r in latest["results"]] == [105252, 64854, 14120, 26278, 69919]
    assert [r["currency"] for r in latest["results"]] == ["AUD"]*4 + ["USD"]
    first = test(0, "--month", "1969-07")
    assert first["meta"]["partial"] and first["meta"]["unavailable"] and not first["meta"]["skipped"]
    assert [r["millions"] for r in first["results"]] == [1342, 910, 230, 202]
    assert test(0, "--month", "1976-07")["results"][-1]["millions"] == 3969
    assert test(0, "--month", "1986-03")["results"][0]["millions"] == 12811
    for date in ("2018-03-29", "2024-03-28", "2026-10-30"):
        assert test(0, "--month", date[:7])["meta"]["observation_date"] == date
    for month in ("", "1969-06", "2026-13", "2026-12", "2026-1"):
        test(2, "--month", month)
    test(2, "--series", "xyz")
    for x in ("", "-1.00", "1.01", "n/a"):
        partial = test(0, text=source.replace(",14120.00,", "," + x + ","))
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["results"] == latest["results"][:2] + latest["results"][3:]
    assert test(0, text=source.replace(",14120.00,", ",1412.00,"))["results"] == latest["results"][-1:]
    early = next(row for row in source.splitlines(True) if row.startswith("31/03/1986"))
    for replacement in ("", early*2, early.replace("31/03", "30/03"), early.replace("31/03", "unknown"),
                        early.replace("12811.00,", "")):
        bad = source.replace(early, replacement)
        other = test(0, text=bad)
        assert other["meta"]["skipped_count"] and other["results"] == latest["results"]
        test(6, "--month", "1986-03", text=bad)
    for old in ("US$ million", "ARFXORCOG", "17-Dec-2026", "30/11/2026", "assets (Gold)"):
        test(6, text=source.replace(old, "unknown"))
    for text in ("", "<html>blocked</html>", source.split("30/11/2026")[0], source.replace("14120.00,", "")):
        test(6, text=text)
    test(6, now=datetime(2026, 12, 16))
    stale = test(0, now=datetime(2027, 2, 7))
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"

    return stale


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture holdings, dates, partial coverage and outages")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == 5 and not data["meta"]["partial"]
        print("[PASS] live", data["meta"]["latest_data"], data["meta"]["available_months"], "months")
