#!/usr/bin/env python3
"""Check D14.1 lending measures, errors and one live release."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/d14.1.csv").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    def test(expected, *args, text=SAMPLE, failure=None, now=datetime(2026, 12, 23), first="2026-08"):
        with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "FIRST", first), \
                patch.object(cli.nzfetch, "fetch_text", return_value=text, side_effect=failure):
            clock.now.return_value = now
            code, data = invoke(*args)
            assert code == expected, data
            return data

    latest = test(0, text="\ufeff" + SAMPLE)
    meta = latest["meta"]
    assert meta["published"] == "2026-12-10" and meta["latest_data"] == "2026-10-31"
    assert meta["returned"] == meta["total_series"] == 63 and meta["paging_complete"] and not meta["partial"]
    assert meta["withheld_count"] == 2 and "section 5" in meta["licence"]
    values = {r["series_id"]: r["aud_million"] for r in latest["results"]}
    assert values["DLBOLIO"] is values["DLBOLIS"] is None
    assert values["DLBOMIS"] == 23936 and values["DLBOSIP"] == 1221
    assert test(0, "--industry", "Construction", "--size", "medium")["meta"]["returned"] == 3
    assert test(0, "--industry", "other services", "--size", "large")["results"][0]["withheld"]
    older = test(0, "--month", "2026-09", "--industry", "fishing", "--size", "small")
    assert older["results"][0]["aud_million"] == 12627 and older["meta"]["latest_data"] == "2026-10-31"
    for bad in ("", "2026-1", "2026-13", "2026-11", "2019-06"):
        test(2, "--month", bad)
    test(2, "--bad")
    test(2, "--industry", "   ")
    test(2, "--industry", "unknown")
    test(2, "--size", "other")
    for old, new in (("Units", "Scale"), ("Monthly", "Annual"), ("DLBOLIO", "other"),
                     ("$ million", "Number"), ("10-Dec-2026", "06-Dec-2026"), ("30/09", "31/08")):
        assert old in SAMPLE
        test(6, text=SAMPLE.replace(old, new, 1))
    for raw in ("", "nan", "-72"):
        broken = SAMPLE.replace(",13444,", f",{raw},")
        partial = test(0, text=broken)
        assert partial["meta"]["partial"] and partial["meta"]["skipped"][0]["series_id"] == "DLBOSIA"
        assert partial["meta"]["returned"] == 62 and partial["results"][0]["aud_million"] == 114326
        test(6, "--industry", "agriculture", "--size", "small", text=broken)
    for changed in (",416,", ",416,500,"):
        shifted = SAMPLE.replace(",416,,", changed)
        test(6, text=shifted)
        assert test(0, "--month", "2026-09", text=shifted)["meta"]["partial"]
    for text in ("", "<html>blocked</html>", SAMPLE.split("31/10/2026")[0], SAMPLE + "Next page"):
        test(6, text=text)
    stale = test(0, now=datetime(2027, 2, 8))
    test(6, now=datetime(2026, 12, 6))
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"

    return stale


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture D14.1 terms, withheld values, dates, gaps and network failures")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert data["results"] and data["meta"]["paging_complete"]
        print("[PASS] live D14.1", data["meta"]["month"], data["meta"]["available_months"], "months")
