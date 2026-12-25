#!/usr/bin/env python3
"""Check I2 commodity prices, errors and one live release."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "tests/fixtures/i2.csv").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    def test(expected, *args, text=SAMPLE, failure=None, now=datetime(2026, 12, 23), first="2026-10"):
        with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "FIRST", first), \
                patch.object(cli.nzfetch, "fetch_text", return_value=text, side_effect=failure):
            clock.now.return_value = now
            code, data = invoke(*args)
            assert code == expected, data
            return data

    latest = test(0)
    meta = latest["meta"]
    assert meta["published"] == "2026-12-18" and meta["latest_data"] == "2026-12"
    assert meta["unit"] == "Index, 2024/25=100" and meta["available_months"] == 3
    assert meta["returned"] == meta["total_series"] == 21 and meta["paging_complete"] and not meta["partial"]
    assert "preliminary" in meta["note"] and "section 5" in meta["licence"]
    aud = test(0, "--currency", "aud")
    assert [r["index"] for r in aud["results"]] == [109.9, 133.0, 106.8, 118.4, 96.6, 111.3, 99.8]
    older = test(0, "--month", "2026-11", "--currency", "SDR")
    assert older["results"][0]["index"] == 112.1 and older["meta"]["latest_data"] == "2026-12"
    for bad in ("", "2026-1", "2026-13", "2027-01", "1982-06"):
        test(2, "--month", bad)
    for currency in ("", "NZD", "A$"):
        test(2, "--currency", currency)
    test(2, "--bad")
    for old, new in (("Units", "Scale"), ("Monthly", "Yearly"), ("GRCPAIAD", "other"),
                     ("2024/25", "2023/24"), ("18-Dec-2026", "19-Dec-2026"), ("30/11", "31/10")):
        assert old in SAMPLE
        test(6, text=SAMPLE.replace(old, new, 1))
    for raw in ("", "nan", "0.0", "111.1%"):
        partial = test(0, text=SAMPLE.replace(",111.1,", f",{raw},"))
        assert partial["meta"]["partial"] and partial["meta"]["skipped"][0]["series_id"] == "GRCPAIUSD"
        assert partial["meta"]["returned"] == 20
    shifted = SAMPLE.replace(",112.1,", ",")
    test(6, "--month", "2026-11", text=shifted)
    assert test(0, text=shifted)["meta"]["partial"]
    for text in ("", "<html>blocked</html>", SAMPLE.split("31/12/2026")[0],
                 SAMPLE.replace("31/01/2027", "31/01/2027,5.5"), SAMPLE.replace("2024/25", "2024/26")):
        test(6, text=text)
    stale = test(0, now=datetime(2027, 2, 8))
    test(6, now=datetime(2026, 12, 17))
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"
    history = SAMPLE.split("31/10/2026")[0].replace("18-Dec-2026", "02-Feb-2009").replace("2024/25", "2007/08")
    history += (ROOT / "tests/fixtures/transition.csv").read_text(encoding="utf-8")
    kwargs = dict(text=history, first="2008-12", now=datetime(2009, 2, 5))
    dec = test(0, "--month", "2008-12", **kwargs)
    assert dec["meta"]["returned"] == 15 and not dec["meta"]["partial"]
    jan = test(0, "--currency", "USD", **kwargs)
    assert jan["meta"]["returned"] == 7 and jan["results"][-1]["index"] == 79.8

    return stale


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture I2 bases, currencies, spot coverage, dates, gaps and network failures")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert data["results"] and data["meta"]["paging_complete"]
        print("[PASS] live I2", data["meta"]["month"], data["meta"]["available_months"], "months")
