#!/usr/bin/env python3
"""Offline CLI contract and RBA calendar checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures


def invoke(args, source, expected):
    options = {"side_effect": source} if isinstance(source, Exception) else {"return_value": source}
    with patch.object(cli.nzfetch, "fetch_text", **options) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=cli.ZoneInfo(cli.ZONE))
        output = io.StringIO()
        with redirect_stdout(output):
            code = cli.main([*args, "--json"])
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result["meta"]["source_url"].startswith(cli.BASE)
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        if source is None:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return result


def check():
    page = check_fixtures()
    args = ["all"]
    data = invoke(args, page, 0)
    assert data["meta"]["latest_data"] == "2027-04-06" and data["meta"]["complete"]
    first = invoke(["decision", "--limit", "1"], page, 0)
    assert not first["meta"]["complete"] and first["meta"]["total"] == 2
    assert first["results"][0]["scheduled_at"] == "2027-02-09T14:30+11:00"
    invoke(["payment"], None, 2)
    invoke(["meeting", "--limit", "0"], None, 2)
    tz = cli.ZoneInfo(cli.ZONE)
    after = cli.parse_calendar(page, datetime(2027, 2, 9, 14, 31, tzinfo=tz))
    assert [r["kind"] for r in after[:3]] == ["meeting", "conference", "minutes"]
    try:
        cli.parse_calendar(page, datetime(2027, 4, 7, tzinfo=tz))
    except ValueError as exc:
        assert "No current" in str(exc)
    else:
        raise AssertionError("Accepted expired calendar")
    for broken in ("", page + page, page.replace("+10:00", "+11:00"), page.replace("AEDT", "AEST"),
                   page.replace("Decision Statement", "Decision Report"), page.replace("2.30", "1.30"),
                   page.replace("Media conference", "Other"), page.replace(' datetime="', ' old="'),
                   page.split("<footer")[0], page + '<a rel="next">Next</a>',
                   "\n".join(line for line in page.splitlines() if "Decision Statement" not in line)):
        invoke(args, broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-rba-calendar", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
