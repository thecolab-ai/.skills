#!/usr/bin/env python3
"""Check banknote values and counterfeit detections."""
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


def sample(quarterly):
    # Keep the five real observations and fill the intervening periods synthetically.
    with (FIX / ("a7.csv" if quarterly else "a6.csv")).open(encoding="utf-8") as f:
        rows = list(csv.reader(f))
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerows(rows[:11])
    known = {row[0]: row for row in rows[11:]}
    step = 3 if quarterly else 1
    for year in range(2003 if quarterly else 1984, 2027):
        for m in range(step, 13, step):
            if year == 2026 and m > (3 if quarterly else 11):
                break
            if quarterly:
                day = datetime(year, m, calendar.monthrange(year, m)[1])
                values = [1]*5+[5]+["0.1"]*6
            else:
                day = cli.observation(year, m)
                values = [1 if cli.active(key, day) else "" for key in cli.ISSUE_IDS[:-1]]
                values.append(values.count(1))
            stamp = day.strftime("%d-%b-%Y")
            writer.writerow(known.get(stamp, [stamp, *values]))
    return out.getvalue()


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == (cli.A7 if "--counterfeits" in args else cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    source = sample(False)

    def test(expected, *args, text=source, failure=None, now=datetime(2026, 12, 23)):
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_text", return_value=text, side_effect=failure):
            clock.now.return_value = now
            code, data = invoke(*args)
            assert code == expected, data
            return data

    a7 = sample(True)
    flag = "--counterfeits"
    latest = test(0)
    assert latest["meta"]["latest_data"] == "2026-11-30" and latest["meta"]["published"] == "2026-12-01"
    assert not latest["meta"]["partial"] and latest["meta"]["available_periods"] == 515
    assert latest["results"][-1]["value"] == 111865 and latest["results"][-1]["unit"] == "AUD million"
    assert latest["results"][0]["title"] == "$5 notes" and len(latest["results"]) == 6
    early = test(0, "--period", "1984-01")
    assert early["meta"]["observation_date"] == "1984-01-25" and len(early["results"]) == 7
    assert early["results"][-2]["value"] == 3661 and early["results"][-2]["series_id"] == "ARBAB50M"
    assert len(test(0, "--period", "1984-03")["results"]) == 8
    q = test(0, flag, text=a7)
    assert q["meta"]["period"] == "2026-Q1" and not q["meta"]["partial"]
    assert q["results"][5]["value"] == 15577 and q["results"][5]["unit"] == "quarterly detections"
    assert q["results"][-1]["value"] == 20.0 and q["results"][-1]["unit"].startswith("annual")
    assert q["results"][6]["value"] == 0
    assert test(0, flag, "--period", "2003-Q1", text=a7)["results"][0]["value"] == 3
    for value in ("", "1983-12", "2026-13", "2026-12", "2026-Q1"):
        test(2, "--period", value)
    test(2, flag, "--period", "2026-01", text=a7)
    test(2, flag, "--period", "2026-Q2", text=a7)
    test(2, "--denomination", "unknown")
    for old in ("$ million", "Month-end", "ARBAB100M", "01-Dec-2026", "30-Nov-2026"):
        test(6, text=source.replace(old, "unknown"))
    for old in ("Annual", "PPM", "CRBACTB", "31-Mar-2026"):
        test(6, flag, text=a7.replace(old, "unknown"))
    for table, options in [(source, ()), (a7, (flag,))]:
        test(6, *options, text=table[:table.rindex("\n", 0, -1)])
        stale = test(0, *options, text=table, now=datetime(2027, 2, 1))
    test(6, now=datetime(2026, 11, 30))
    test(6, text="")
    test(6, text=source.replace("111865", "1118"))
    row = next(r for r in source.splitlines(True) if r.startswith("25-Jan-1984"))
    for replacement in ("", row*2, row.replace("25-Jan", "24-Jan"), row.replace("88,", "")):
        bad = source.replace(row, replacement)
        other = test(0, text=bad)
        assert other["meta"]["partial"] and other["results"] == latest["results"]
        test(6, "--period", "1984-01", text=bad)
    bad = test(0, text=source.replace("54648", ""))
    assert bad["meta"]["partial"] and bad["results"][-2]["value"] is None
    assert bad["results"][-1]["value"] == 111865 and bad["meta"]["skipped_count"] == 1
    bad = test(0, flag, text=a7.replace("15577", "15576"))
    assert bad["meta"]["partial"] and bad["results"][5]["value"] is None and bad["results"][-1]["value"] == 20
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"

    return stale


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture banknote values, quarterly detections, annual rates, dates and errors")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == 6 and not data["meta"]["partial"]
        print("[PASS] live", data["meta"]["period"], data["meta"]["available_periods"], "months")
