#!/usr/bin/env python3
"""Check D10 margin lending measures, errors and one live release."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/d10.csv").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    def test(expected, *args, text=SAMPLE, failure=None, now=datetime(2026, 12, 23), first="2026-Q1"):
        with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "FIRST", first), \
                patch.object(cli.nzfetch, "fetch_text", return_value=text, side_effect=failure):
            clock.now.return_value = now
            code, data = invoke(*args)
            assert code == expected, data
            return data

    latest = test(0, text="\ufeff" + SAMPLE)
    meta = latest["meta"]
    assert meta["published"] == "2026-12-10" and meta["latest_data"] == "2026-09-30"
    assert meta["returned"] == meta["total_series"] == 5 and meta["paging_complete"] and not meta["partial"]
    assert "section 5" in meta["licence"] and "APRA" in meta["attribution"]
    values = {r["series_id"]: (r["value"], r["unit"]) for r in latest["results"]}
    assert values["DMLMLT"] == (13314, "AUD million") and values["DMLNLMC"] == (486, "loans")
    assert values["DMLNCA"] == (72, "thousand accounts") and "DMLMLPF" not in values
    older = test(0, "--quarter", "2026-Q1")
    assert older["results"][0]["value"] == 14610 and older["meta"]["latest_data"] == "2026-09-30"
    for bad in ("", "2026-1", "2026-Q5", "2026-Q4", "1999-Q1"):
        test(2, "--quarter", bad)
    test(2, "--bad")
    for old, new in (("Units", "Scale"), ("Quarterly", "Monthly"), ("DMLNCA", "other"),
                     ("'000", "Number"), ("10-Dec-26", "11-Dec-26"), ("30/06", "31/03")):
        assert old in SAMPLE
        test(6, text=SAMPLE.replace(old, new, 1))
    for raw in ("", "nan", "-72"):
        partial = test(0, text=SAMPLE.replace(",72,,486", f",{raw},,486"))
        assert partial["meta"]["partial"] and partial["meta"]["skipped"][0]["series_id"] == "DMLNCA"
        assert partial["meta"]["returned"] == 4 and partial["results"][-1]["value"] == 486
    shifted = SAMPLE.replace(",72,,486", ",72,486")
    test(6, text=shifted)
    assert test(0, "--quarter", "2026-Q2", text=shifted)["meta"]["partial"]
    for text in ("", "<html>blocked</html>", SAMPLE.split("30/09/2026")[0], SAMPLE + "Next page"):
        test(6, text=text)
    stale = test(0, now=datetime(2027, 4, 8))
    test(6, now=datetime(2026, 12, 9))
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"
    history = SAMPLE.split("31/03/2026")[0].replace("10-Dec-26", "10-Dec-19")
    history += (ROOT / "tests/fixtures/transition.csv").read_text(encoding="utf-8")
    for q, key, value in (("2019-Q2", "DMLANMCC", 0), ("2019-Q3", "DMLNLMC", 906)):
        data = test(0, "--quarter", q, text=history, first="2019-Q2", now=datetime(2019, 12, 11))
        assert not data["meta"]["partial"] and data["meta"]["returned"] == 6
        assert data["results"][-1]["series_id"] == key and data["results"][-1]["value"] == value

    return stale


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture D10 terms, series transition, dates, gaps and network failures")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert data["results"] and data["meta"]["paging_complete"]
        print("[PASS] live D10", data["meta"]["quarter"], data["meta"]["available_quarters"], "quarters")
