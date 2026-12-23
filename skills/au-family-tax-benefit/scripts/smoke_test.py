#!/usr/bin/env python3
"""Check Family Tax Benefit rates."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/a.html").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == (cli.PART_B if "B" in args else cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    def test(expected, *args, page=PAGE, failure=None, now=datetime(2026, 12, 23)):
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
            clock.now.return_value = now
            code, data = invoke(*args)
            assert code == expected, data
            return data

    b = (ROOT / "tests/fixtures/b.html").read_text(encoding="utf-8")
    args = ("--part", "B")
    data = test(0)
    assert data["meta"]["basis"] == "for each child per fortnight" and not data["meta"]["partial"]
    rows = data["results"]
    assert [r["amount_aud"] for r in rows] == ["$75.60", "$235.48", "$306.46", "$306.46"]
    assert rows[0]["rate"] == "base" and "study requirements" in rows[-1]["condition"]
    family = test(0, *args, page=b)
    assert family["meta"]["basis"] == "per family each fortnight" and not family["meta"]["partial"]
    assert [r["amount_aud"] for r in family["results"]] == ["$200.34", "$139.86"]
    test(2, "--part", "other")
    test(6, now=datetime(2027, 7, 1))
    test(0, now=datetime(2027, 6, 30))
    test(6, now=datetime(2026, 6, 30))
    for page in ("", PAGE[:-10], PAGE + '<a rel="next">Next</a>', PAGE.replace("for each child", "per family"),
                 PAGE.replace("2026-07-01", "2025-07-01"), PAGE.replace("</ul>", "</ul><p>if employed</p>"), b):
        test(6, page=page)
    corrupted = test(0, page=PAGE.replace("235.48", "235.4\ufffd", 1))
    assert corrupted["results"] == rows[:1] + rows[2:] and corrupted["meta"]["partial"]
    assert corrupted["meta"]["missing"] == ["for a child 0 to 12 years"]
    assert corrupted["meta"]["skipped_count"] == 1
    test(6, page=PAGE.replace("The maximum rate for each", "The maximum rate for eac\ufffd"))
    for n, value in enumerate(("$75.60", "$235.48", "$306.46")):
        for bad in ("", "TBC", f'<span style="text-decoration:line-through">{value}</span>'):
            item = test(0, page=PAGE.replace(value, bad, 1))
            assert item["results"] == rows[:n]+rows[n+1:] and item["meta"]["partial"]
            assert item["meta"]["skipped_count"] == 1
    assert test(0, page=PAGE.replace("$235.48", "<strong>$235.48</strong>&nbsp;"))["results"] == rows
    assert test(0, page=PAGE.replace("study requirements", "other tests"))["results"] == rows[:-1]
    assert test(0, page=PAGE.replace("0 to 12", "13 to 15"))["results"] == [rows[0], rows[3]]
    assert test(0, *args, page=b.replace("$139.86", "N/A"))["results"] == family["results"][:1]
    test(6, *args, page=b.replace("Parental Leave Pay", "another payment"))
    test(6, *args, page=b.replace("each fortnight", "per year"))
    test(6, *args, page=b.replace("$", ""))
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture payment basis, study, leave, financial year, partial rates and outages")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == 4 and not data["meta"]["partial"]
        print("[PASS] live Part A", data["meta"]["latest_data"], data["meta"]["returned"], "rows")
