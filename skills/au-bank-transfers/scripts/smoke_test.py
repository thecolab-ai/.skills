#!/usr/bin/env python3
"""Check C6.1 payment measures, errors and one live release."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/c6.1.csv").read_text(encoding="utf-8")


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
    assert meta["published"] == "2026-12-07" and meta["latest_data"] == "2026-10-31"
    assert meta["returned"] == meta["total_series"] == 16 and meta["paging_complete"] and not meta["partial"]
    assert "section 5" in meta["licence"]
    values = {r["series_id"]: (r["value"], r["unit"]) for r in latest["results"]}
    assert values["CCDEPNPPPIN"] == (59616.8, "thousand payments")
    assert values["CCDEPNPPPTV"] == (405.6, "AUD million") and values["CCDEPDEPTV"][0] == 1598056.5
    older = test(0, "--month", "2026-08")
    assert older["results"][0]["value"] == 185197.6 and older["meta"]["latest_data"] == "2026-10-31"
    for bad in ("", "2026-1", "2026-13", "2026-11", "2001-12"):
        test(2, "--month", bad)
    test(2, "--bad")
    for old, new in (("Units", "Scale"), ("Monthly", "Annual"), ("CCDEPNPPTN", "other"),
                     ("'000", "Number"), ("07-Dec-2026", "06-Dec-2026"), ("30/09", "31/08")):
        assert old in SAMPLE
        test(6, text=SAMPLE.replace(old, new, 1))
    for raw in ("", "nan", "-72.0"):
        partial = test(0, text=SAMPLE.replace(",900.3,", f",{raw},"))
        assert partial["meta"]["partial"] and partial["meta"]["skipped"][0]["series_id"] == "CCDEPNPPPTN"
        assert partial["meta"]["returned"] == 15 and partial["results"][-1]["value"] == 405.6
    shifted = SAMPLE.replace(",900.3,", ",")
    test(6, text=shifted)
    assert test(0, "--month", "2026-09", text=shifted)["meta"]["partial"]
    for text in ("", "<html>blocked</html>", SAMPLE.split("31/10/2026")[0], SAMPLE + "Next page"):
        test(6, text=text)
    stale = test(0, now=datetime(2027, 2, 8))
    test(6, now=datetime(2026, 12, 6))
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"
    history = SAMPLE.split("31/08/2026")[0].replace("07-Dec-2026", "07-Apr-2023")
    history += (ROOT / "tests/fixtures/transition.csv").read_text(encoding="utf-8")
    for month, total, value in (("2023-01", 12, 84893.7), ("2023-02", 16, 0.7)):
        data = test(0, "--month", month, text=history, first="2023-01", now=datetime(2023, 4, 8))
        assert not data["meta"]["partial"] and data["meta"]["returned"] == total
        assert data["results"][-1]["value"] == value

    return stale


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture C6.1 terms, series transition, dates, gaps and network failures")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert data["results"] and data["meta"]["paging_complete"]
        print("[PASS] live C6.1", data["meta"]["month"], data["meta"]["available_months"], "months")
