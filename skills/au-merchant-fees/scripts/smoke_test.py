#!/usr/bin/env python3
"""Check historical blanks, latest quarter and live C3 download."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"


def sample():
    # Keep real C3 total fee columns at five endpoints, padding unrelated
    # columns and bridging other quarters with synthetic values.
    import csv
    rows = list(csv.reader((FIX / "fees.csv").read_text(encoding="utf-8").splitlines()))
    known = {row[0]: row[1:] for row in rows[9:]}
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(rows[0])
    for row in rows[1:9]:
        writer.writerow(row + [""] * 36)
    for year in range(2003, 2027):
        for index, end in enumerate(("31/03", "30/06", "30/09", "31/12"), 1):
            period = f"{year}-Q{index}"
            if period > "2026-Q3":
                break
            label = f"{end}/{year}"
            amounts = known.get(label, ["1.00" if cli.active(key, period) else "" for key in cli.SERIES])
            writer.writerow([label, *amounts] + [""] * (29 if period <= "2020-Q2" else 36))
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
    csv = sample()

    def test(expected, *args, text=csv, failure=None, now=datetime(2026, 12, 23)):
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_text", return_value=text, side_effect=failure):
            clock.now.return_value = now
            code, data = invoke(*args)
            assert code == expected, data
            return data

    latest = test(0)
    assert "RBA Financial Data terms, section 5" in latest["meta"]["licence"]
    assert latest["meta"]["latest_data"] == "2026-09-30" and latest["meta"]["published"] == "2026-11-09"
    assert latest["meta"]["returned"] == 25 and not latest["meta"]["partial"]
    assert latest["meta"]["available_quarters"] == 95 and latest["meta"]["paging_complete"]
    assert latest["results"][0]["percent"] == 0.54
    assert test(0, "--quarter", "2003-Q1")["results"][0]["percent"] == 1.45
    assert test(0, "--quarter", "2020-Q2", "--network", "combined")["results"][2]["percent"] == 0.86
    assert test(0, "--quarter", "2020-q3", "--network", "visa")["results"][0]["percent"] == 0.46
    assert test(0, "--network", "amex")["results"][0]["percent"] == 1.35
    for network in ("combined", "diners", "bad"):
        test(2, "--network", network)
    for period in ("2026-03", "2026-Q4", "2002-Q1"):
        test(2, "--quarter", period)
    broken = csv.replace("30/09/2026,,,0.54", "30/09/2026,,,")
    partial = test(0, text=broken)
    assert partial["meta"]["partial"] and partial["meta"]["skipped"][0]["series_id"] == "CMFVDT"
    assert len(partial["results"]) == 24
    short = csv.replace("30/06/2020,0.62,", "30/06/2020,")
    test(6, "--quarter", "2020-Q2", text=short)
    assert test(0, text=short)["meta"]["skipped_count"] == 1
    for old in ("Per cent", "Original", "TOTAL merchant fees", "CMFMDT", "09-Nov-2026", "31/12/2009"):
        assert old in csv
        test(6, text=csv.replace(old, "unknown", 1))
    for text in ("", "<html>blocked</html>", csv.split("30/09/2026")[0],
                 csv.replace("30/09/2026", "29/09/2026")):
        test(6, text=text)
    test(6, now=datetime(2026, 11, 8))
    stale = test(0, now=datetime(2027, 3, 22))
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"

    return stale


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture quarterly C3 values, dates and errors")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == data["meta"]["total_series"] and not data["meta"]["partial"]
        print("[PASS] live", data["meta"]["quarter"], data["meta"]["available_quarters"], "quarters")
