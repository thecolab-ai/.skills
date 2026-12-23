#!/usr/bin/env python3
"""Offline checks for listing completeness and errors."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures

LAST = (SAMPLE.replace("1&nbsp;-&nbsp;1", "2&nbsp;-&nbsp;2").replace("/example", "/another")
        .replace("Example", "Another").replace("3 Jan 2027", "20 May 2027").replace("AEDT", "AEST")
        .replace('<a rel="next" href="/jobs/search?page=2">Next</a>', ""))


def invoke(code, first=SAMPLE, last=LAST, args=(), year=2027):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[first, last]) as fetch, \
            patch.object(cli.time, "sleep") as pause:
        clock.now.return_value = datetime(year, 2, 1, tzinfo=timezone.utc)
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    else:
        pause.assert_called_once_with(5)
        assert fetch.call_args.args[0] == cli.URL + "?page=2"
        assert data["meta"]["total"] == 2 and data["meta"]["complete"]
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    rows = invoke(0, args=["--agency", "department of justice"])["results"]
    assert rows[0]["deadline_passed"] and not rows[1]["deadline_passed"]
    assert rows[1]["closes_at"] == "2027-05-20T23:55:00+10:00"
    assert invoke(0, args=["--title", "ANOTHER"])["results"] == rows[1:]
    invoke(2, args=["--agency", "unknown"])
    invoke(2, args=["--title", "unknown"])
    invoke(2, args=["--title", " "])
    invoke(6, year=2029)
    invoke(6, first=SAMPLE.replace("page=2", "page=3"))
    for bad in (SAMPLE, LAST[:-20], LAST.replace("of <b>2", "of <b>3"),
                LAST.replace("location_icon", "changed"), LAST.replace("AEST", "UTC"),
                LAST.replace("/another", "/example"), LAST.replace("<article", "<div")):
        invoke(6, last=bad)
    invoke(4, last="")
    invoke(4, first=cli.nzfetch.Blocked("blocked"))
    invoke(5, last=cli.nzfetch.FetchError("timeout"))
    assert invoke(4, last=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))["error"]["retry_after"] == "60"
    report["checks"].extend(["pagination", "closing_times", "filters", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
