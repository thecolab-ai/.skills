#!/usr/bin/env python3
"""Check historical blanks, latest month and live business finance download."""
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
    # Real headers and four observations. Fill intervening months synthetically.
    with (FIX / "d14.1.csv").open(encoding="utf-8") as f:
        rows = list(csv.reader(f))
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerows(rows[:9])
    known = {row[0]: row for row in rows[9:]}
    for year in range(2019, 2027):
        for m in range(1, 13):
            period = f"{year}-{m:02}"
            if not cli.FIRST <= period <= "2026-10":
                continue
            label = f"{calendar.monthrange(year, m)[1]}/{m:02}/{year}"
            writer.writerow(known.get(label, [label] + rows[9][1:]))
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
    assert m["returned"] == 21 and m["available_months"] == 88 and m["partial"] and m["paging_complete"]
    assert m["national_total"]["aud_million"] == 1386840 and "all financial" in m["coverage"]
    assert m["unpublished"] == ["DLBOLIO", "DLBOLIS"] and not m["skipped"]
    assert latest["results"][-1]["medium"]["aud_million"] == 23936
    assert latest["results"][-1]["large"]["aud_million"] is None
    assert latest["results"][16]["large"]["aud_million"] is None
    trio = test(0, "--industry", "Construction")
    assert not trio["meta"]["partial"] and trio["meta"]["returned"] == 3
    assert [r["small"]["aud_million"] for r in trio["results"]] == [4830, 1256, 17241]
    old = test(0, "--month", "2023-03", "--industry", "public administration")
    assert old["meta"]["national_total"]["aud_million"] == 1007232 and "selected" in old["meta"]["coverage"]
    assert old["results"][0]["medium"]["aud_million"] == 294
    new = test(0, "--month", "2023-04")
    assert new["meta"]["national_total"]["aud_million"] == 1016963 and "Mixed" in new["meta"]["coverage"]
    for month in ("", "2019-06", "2026-13", "2026-11", "2026-1"):
        test(2, "--month", month)
    for name in ("", "  ", "absent label"):
        test(2, "--industry", name)
    damaged = test(0, "--industry", "mining", text=source.replace(",3740,", ",,"))
    assert damaged["meta"]["partial"] and damaged["meta"]["skipped"][0]["series_id"] == "DLBOMIB"
    assert damaged["results"][0]["medium"]["aud_million"] is None
    assert damaged["results"][0]["large"]["aud_million"] == 23582
    assert test(0, text=source.replace(",3740,", ",0,"))["results"][1]["medium"]["aud_million"] == 0
    early = next(row for row in source.splitlines(True) if row.startswith("31/03/2023"))
    for replacement in ("", early*2, early.replace("31/03/2023", "30/03/2023"),
                        early.replace("31/03/2023", "unknown"), early.replace("1007232,", "")):
        bad = source.replace(early, replacement)
        other = test(0, text=bad)
        assert other["meta"]["skipped_count"] and other["results"] == latest["results"]
        test(6, "--month", "2023-03", text=bad)
    for old in ("million", "Original", "DLBOTTXSF", "10-Dec-2026", "31/10/2026", "Small business"):
        assert old in source
        test(6, text=source.replace(old, "unknown", 1))
    for text in ("", "<html>blocked</html>", source.split("31/10/2026")[0], source.replace("3740,", "")):
        test(6, text=text)
    test(6, now=datetime(2026, 12, 6))
    stale = test(0, now=datetime(2027, 2, 1))
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"

    return stale


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture monthly business finance values, dates and errors")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == data["meta"]["total_industries"] and not data["meta"]["skipped"]
        print("[PASS] live", data["meta"]["month"], data["meta"]["available_months"], "months")
