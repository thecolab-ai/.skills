#!/usr/bin/env python3
"""Check the CRICOS CLI offline with public course records."""
import io
import json
from contextlib import redirect_stdout
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import TODAY, archive, fixtures, resource


def invoke(code, body=None, course="001961j", today=TODAY, error=None, size=None):
    response = resource()
    body = archive() if body is None else body
    response["result"]["size"] = len(body) if size is None else size
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_json", return_value=response, side_effect=error), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", cli.URL)):
        clock.now.return_value = datetime.combine(today, datetime.min.time())
        assert cli.main([course, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    assert invoke(0)["meta"]["location_rows"] == 2
    assert invoke(0, course="0100139")["results"][0]["Course Name"] == "Master of Business Analytics"
    for course in ("00025B", "999999X", "--bad"):
        invoke(2, course=course)
    for bad in (b"", archive()[:-20], archive(("Courses", b"Expired", b"Status")),
                archive(("Courses", b"001961J", b"0100139")),
                archive(("Course Locations", b"00025B", b"00002J")),
                archive(("Courses", b"146,765", b"invalid"))):
        invoke(6, body=bad)
    invoke(6, today=date(2027, 3, 1))
    invoke(6, today=date(2026, 9, 1))
    invoke(6, size=1)
    invoke(4, error=cli.nzfetch.Blocked("blocked"))
    invoke(5, error=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(4, error=limited)["error"]["retry_after"] == "45"
    report["checks"].extend(["course_code", "locations", "snapshot", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
