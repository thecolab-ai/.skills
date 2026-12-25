#!/usr/bin/env python3
"""Check historical blanks, latest quarter and live E2 download."""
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
    recent = (FIX / "recent.csv").read_text(encoding="utf-8")
    early = (FIX / "early.csv").read_text(encoding="utf-8")
    # Keep real endpoints, bridge them with synthetic data to exercise gap detection.
    middle = []
    for year in range(1988, 2026):
        for day in ("31/03", "30/06", "30/09", "31/12"):
            if year == 1988 and day != "31/12":
                continue
            values = ["1.0"] * 8
            if year < 1990:
                values[4] = ""
            middle.append(f"{day}/{year}," + ",".join(values))
    return recent.replace("31/03/2026", early + "\n".join(middle) + "\n31/03/2026")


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
    assert latest["meta"]["latest_data"] == "2026-09-30" and latest["meta"]["published"] == "2026-12-18"
    assert latest["meta"]["returned"] == 8 and latest["meta"]["paging_complete"]
    assert latest["results"][4]["adjustment"] == "Seasonally adjusted"
    assert latest["results"][4]["source"] == "RBA" and latest["results"][4]["percent"] == 99.5
    row, = test(0, "--quarter", "2026-q2", "--series", "bhfddit")["results"]
    assert row["percent"] == 178.5 and row["source"] == "ABS"
    partial = test(0, "--quarter", "1988-Q2")
    assert partial["meta"]["partial"]
    assert [r["percent"] for r in partial["results"]] == [None, None, 63.2, None, None, None, None, 210.1]
    gap = csv.replace("30/06/2000," + ",".join(["1.0"] * 8), "30/06/2000," + "1.0," * 7)
    assert gap != csv
    unrelated = test(0, "--quarter", "2019-Q4", "--series", "BHFADIT", text=gap)
    assert unrelated["results"][0]["percent"] == 1.0
    assert unrelated["meta"]["partial"] and unrelated["meta"]["missing_count"] == 1
    assert unrelated["meta"]["missing_observations"] == [{"quarter": "2000-Q2", "series_id": "BHFADIFA"}]
    mixed = test(0, "--quarter", "2000-Q2", text=gap)
    assert mixed["results"][-1]["percent"] is None and mixed["results"][0]["percent"] == 1.0
    test(6, "--quarter", "2000-Q2", "--series", "BHFADIFA", text=gap)
    test(6, text=csv.replace("178.0,", ""))
    for args in (("--quarter", "1988-Q2", "--series", "BHFDDIO"), ("--series", "unknown"),
                 ("--quarter", "2026-Q4"), ("--quarter", "2026-Q5"), ("--quarter", ""), ("--bad",)):
        test(2, *args)
    for old, new in (("Units", "Scale"), ("BHFDA", "changed"), ("134.3", "nan"),
                     ("30/06/2026", "31/03/2026"), ("30/09/2026", "29/09/2026"), ("456.9", "456"),
                     ("Per cent", "AUD"), ("Seasonally adjusted", "Original"), ("18-Dec-2026", "16-Dec-2026")):
        assert old in csv
        test(6, text=csv.replace(old, new, 1))
    for text in ("", "<html>challenge</html>", csv.split("30/09/2026")[0],
                 csv.replace("30/06/1988,,,63.2,,,,,210.1\n", "")):
        test(6, text=text)
    test(6, now=datetime(2026, 12, 17))
    stale = test(0, now=datetime(2027, 5, 1))
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"

    return stale


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture quarterly E2 values, dates and errors")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == len(cli.TITLES) and not data["meta"]["partial"]
        print("[PASS] live", data["meta"]["quarter"], data["meta"]["available_quarters"], "quarters")
