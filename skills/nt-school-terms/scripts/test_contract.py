#!/usr/bin/env python3
"""Test NT education calendar layouts and failures offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import TODAY, fixtures, sample


SAMPLE = sample()


def invoke(code, page=SAMPLE, year="2027", today=TODAY):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
        clock.now.return_value = datetime.combine(today, datetime.min.time())
        assert cli.main([year, "--json"]) == code, out.getvalue()[:300]
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    meta = invoke(0)["meta"]
    assert meta["gunbalanya_pdf"] is None and "Gunbalanya" in meta["warning"]
    link = "https://nt.gov.au/__data/assets/pdf_file/0011/1626734/2027-calendar-for-gunbalanya-independent-public-school.pdf"
    tag = f'<a href="{link}">2027 calendar for Gunbalanya</a>'
    assert invoke(0, SAMPLE + tag)["meta"]["gunbalanya_pdf"] == link
    assert invoke(0, SAMPLE + tag.replace("2027-", "2026-"))["meta"]["gunbalanya_pdf"] is None
    assert invoke(0, today=date(2028, 1, 1))["meta"]["stale"]
    invoke(2, year="1999")
    invoke(2, year="xx")
    for bad in ("", SAMPLE[:-15], SAMPLE + SAMPLE, SAMPLE.replace("Term&nbsp;1", "Term 2"),
                SAMPLE.replace("Wednesday", "Thursday"), SAMPLE.replace("Teachers", "Students", 1),
                SAMPLE.replace("Gunbalanya", "Another"), SAMPLE.replace("Finish", "Start"),
                SAMPLE.replace("Friday 10 December", "Thursday 2 December"), SAMPLE + tag + tag):
        invoke(6, bad)
    invoke(6, today=date(2026, 9, 1))
    invoke(4, cli.nzfetch.Blocked("blocked"))
    invoke(5, cli.nzfetch.FetchError("timeout"))
    assert invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))["error"]["retry_after"] == "60"
    report["checks"].extend(["teacher_student_dates", "school_exception", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
