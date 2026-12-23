#!/usr/bin/env python3
"""Offline visa table and CLI checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=timezone.utc)


def invoke(argv, body="", failure=None, expected=0):
    out = io.StringIO()
    with patch.object(cli, "datetime", Clock), redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_text", return_value=body, side_effect=failure):
        code = cli.main(["medians", *argv, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_medians():
    smoke_test.check_fixture()
    text = smoke_test.SAMPLE.read_text(encoding="utf-8")
    for key in cli.CATEGORIES:
        data = invoke(["--category", key], text)
        assert data["meta"]["total"] == 6 and len(data["results"]) == 1
        assert data["results"][0]["key"] == key
    invoke(["--category", "600"], expected=2)
    invoke([], expected=6)
    for old, new in (("November", "July"), ("2026", "2027"), ("November 2026", "October 2026"),
                     ("57 Days", "57 weeks"), ("77 Days", ""), ("Comments", "Notes"),
                     ("<p>Student</p>", "<p>Visitor</p>"), ("</table>", "")):
        assert old in text
        invoke(["--category", "partner"], text.replace(old, new), expected=6)
    invoke([], failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke([], failure=cli.nzfetch.FetchError("unavailable"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke([], failure=limited, expected=4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_medians()
        report["checks"].append("category coverage, months, units and outages")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
