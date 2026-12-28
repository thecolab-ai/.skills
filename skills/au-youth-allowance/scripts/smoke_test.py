#!/usr/bin/env python3
"""Check Youth Allowance rates."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/student.html").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == (cli.JOB if "jobseeker" in args else cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    def test(expected, *args, page=PAGE, failure=None, now=datetime(2026, 12, 23)):
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli, "fetch", return_value=page, side_effect=failure):
            clock.now.return_value = now
            code, data = invoke(*args)
            assert code == expected, data
            return data

    job = (ROOT / "tests/fixtures/jobseeker.html").read_text(encoding="utf-8")
    args = ("--group", "jobseeker")
    data = test(0)
    assert data["meta"]["latest_data"] == "2026-01-01" and data["meta"]["page_updated"] == "2026-02-02"
    assert not data["meta"]["partial"]
    values = ["$418.90", "$677.20", "$482.40", "$677.20", "$854.20", "$677.20", "$733.20"]
    rows = data["results"]
    assert [r["maximum_aud"] for r in rows] == values
    jobs = test(0, *args, page=job)
    assert jobs["meta"]["latest_data"] == "2026-09-20" and not jobs["meta"]["partial"]
    assert [r["maximum_aud"] for r in jobs["results"]] == values + ["$1,068.20"]
    assert "4 or more dependent children" in jobs["results"][-1]["condition"]
    test(6, page=PAGE + '<a href="?page=2" REL = "nofollow next">More</a>')
    test(2, "--group", "pension")
    test(2, "--group", "")
    for source, options, start in ((PAGE, (), "1 January 2026"), (job, args, "20 September 2026")):
        old = test(0, *options, page=source, now=datetime(2027, 1, 1, 0, 5))
        assert "stale" in old["meta"]["notice"] and old["meta"]["latest_data"].startswith("2026")
        early = source.replace("from " + start, "from 1 January 2027")
        assert "not yet" in test(0, *options, page=early)["meta"]["notice"]
        active = test(0, *options, page=early, now=datetime(2027, 1, 31))
        assert active["meta"]["latest_data"] == "2027-01-01" and "stale" not in active["meta"]["notice"]
    test(6, *args, page=job, now=datetime(2026, 9, 19))
    test(0, *args, page=job, now=datetime(2026, 9, 20))
    for page in ("", PAGE[:-10], PAGE + '<a rel="next">Next</a>', PAGE.replace("fortnightly", "weekly"),
                 PAGE.replace("2026-02-02", "2026-02-01"), PAGE.replace("January", "Unknown"),
                 PAGE.replace("$", ""), PAGE.replace("<table", "<table hidden='hidden'"), job):
        test(6, page=page)
    for bad in ("", "TBC", "$41\ufffd.90", "<s>$418.90</s>", '<span style="text-decoration:line-through">$418.90</span>'):
        item = test(0, page=PAGE.replace("$418.90", bad))
        assert item["results"] == rows[1:] and item["meta"]["partial"]
        assert item["meta"]["missing"] == [rows[0]["condition"]] and item["meta"]["skipped_count"] == 1
    assert test(0, page=PAGE.replace("$418.90", "<b>$418.90</b>&nbsp;"))["results"] == rows
    assert test(0, page=PAGE.replace("A couple, with no children", " A couple, with children "))["results"] == rows[:-2]
    missing = test(0, *args, page=job.replace("4 or more", "5 or more"))
    assert missing["results"] == jobs["results"][:-1] and missing["meta"]["partial"]
    extra = test(0, *args, page=job.replace("</ul>", "</ul>only on weekdays"))
    assert extra["results"] == jobs["results"][:-1] and extra["meta"]["partial"]
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))["error"]["retry_after"] == "45"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture groups, dates, conditions, partial rates and outages")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert len(data["results"]) == 7 and not data["meta"]["partial"]
        print("[PASS] live students", data["meta"]["latest_data"], data["meta"]["returned"], "rows")
