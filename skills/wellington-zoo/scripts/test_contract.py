#!/usr/bin/env python3
"""Offline Zoo parser and command checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(source, code, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    group = invoke(SAMPLE, 0, "prices", "--group", "membership")
    assert group["meta"]["currency"] == "NZD" and group["meta"]["returned"] == 5
    assert invoke(SAMPLE, 0, "prices", "--group", "entry")["meta"]["returned"] == 9
    talks = invoke(SAMPLE, 0, "talks")
    assert talks["meta"]["source_date"] is None and talks["meta"]["paging_complete"]
    assert talks["meta"]["ordinary_hours"] == "9:00am - 4pm"
    invoke(SAMPLE, 2, "prices", "--group", "senior")
    for bad in ("", SAMPLE[:-12], SAMPLE.replace("FREE", ""), SAMPLE.replace("Sample 1", "Sample 0"),
                SAMPLE.replace("General Entry", "Entry"), SAMPLE.replace("Caregivers", "Other"),
                SAMPLE.replace("</html>", '<a rel="next">Next</a></html>'),
                SAMPLE.replace("timeline__price", "price"), SAMPLE.replace("BannerSubtext", "Other")):
        invoke(bad, 6, "prices")
    for bad in (SAMPLE.replace("AFTERNOON", "Later"), SAMPLE.replace("1:30PM", "11:30AM"),
                SAMPLE.replace("9:45AM", ""), SAMPLE.replace("12:15PM", "2:15PM"),
                SAMPLE.replace("Talk Times", "Upcoming events")):
        invoke(bad, 6, "talks")
    invoke(cli.nzfetch.Blocked("403"), 4, "talks")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "prices")
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="15"), 4, "prices")
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
