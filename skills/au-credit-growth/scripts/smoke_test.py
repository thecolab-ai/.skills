#!/usr/bin/env python3
"""Check D1 credit measures, errors and one live release."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/d1.csv").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    def test(expected, *args, text=SAMPLE, failure=None, now=datetime(2026, 12, 23), first="2026-09"):
        with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "FIRST", first), \
                patch.object(cli.nzfetch, "fetch_text", return_value=text, side_effect=failure):
            clock.now.return_value = now
            code, data = invoke(*args)
            assert code == expected, data
            return data

    latest = test(0, text="\ufeff" + SAMPLE)
    meta = latest["meta"]
    assert meta["published"] == "2026-12-21" and meta["latest_data"] == "2026-11-30"
    assert meta["returned"] == meta["total_series"] == 16 and meta["paging_complete"] and not meta["partial"]
    assert "section 5" in meta["licence"]
    rates = {r["series_id"]: r["percent"] for r in latest["results"]}
    assert rates["DGFACHM"] == 0.4 and rates["DGFACIH12"] == 7.5
    assert rates["DGFACNF12"] == 8.0 and rates["DGFACNW12"] == 8.1 and "DGFAC12" not in rates
    older = test(0, "--month", "2026-09")
    assert older["results"][1]["percent"] == 7.0 and older["meta"]["latest_data"] == "2026-11-30"
    for bad in ("", "2026-1", "2026-13", "2026-12", "1976-08"):
        test(2, "--month", bad)
    test(2, "--bad")
    for old, new in (("Units", "Scale"), ("Monthly growth", "Annual growth"), ("DGFACIHM", "other"),
                     ("Per cent", "AUD"), ("21-Dec-2026", "20-Dec-2026"), ("31/10", "30/09")):
        assert old in SAMPLE
        test(6, text=SAMPLE.replace(old, new, 1))
    for raw in ("", "nan", "7.5%"):
        partial = test(0, text=SAMPLE.replace(",0.2,7.5,", f",0.2,{raw},"))
        assert partial["meta"]["partial"] and partial["meta"]["skipped"][0]["series_id"] == "DGFACIH12"
        assert partial["meta"]["returned"] == 15
    shifted = SAMPLE.replace(",0.2,7.5,", ",0.2,")
    test(6, text=shifted)
    assert test(0, "--month", "2026-10", text=shifted)["meta"]["partial"]
    for text in ("", "<html>blocked</html>", SAMPLE.split("30/11/2026")[0]):
        test(6, text=text)
    stale = test(0, now=datetime(2027, 2, 8))
    test(6, now=datetime(2026, 12, 20))
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"
    history = SAMPLE.split("30/09/2026")[0].replace("21-Dec-2026", "30-Sep-2019")
    history += (ROOT / "tests/fixtures/transition.csv").read_text(encoding="utf-8")
    def historical(month):
        data = test(0, "--month", month, text=history, first="2019-06", now=datetime(2019, 10, 1))
        assert not data["meta"]["partial"]
        return {r["series_id"]: r["percent"] for r in data["results"]}
    assert historical("2019-06")["DGFACBM"] == 0.0
    assert "DGFACM" not in historical("2019-07")
    august = historical("2019-08")
    assert august["DGFACNWM"] == 0.3 and "DGFACNW12" not in august and august["DGFACIHM"] == -0.1

    return stale


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture D1 terms, series transition, dates, gaps and network failures")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert data["results"] and data["meta"]["paging_complete"]
        print("[PASS] live D1", data["meta"]["month"], data["meta"]["available_months"], "months")
