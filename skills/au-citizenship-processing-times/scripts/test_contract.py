#!/usr/bin/env python3
"""Offline citizenship processing time contract."""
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
        code = cli.main(["times", *argv, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_times():
    smoke_test.check_fixture()
    text = smoke_test.SAMPLE.read_text(encoding="utf-8")
    for kind, count in (("conferral", 3), ("descent", 1), ("evidence", 1)):
        data = invoke(["--type", kind], text)
        assert data["meta"]["total"] == 5 and len(data["results"]) == count
        assert all(r["category"] == kind for r in data["results"])
    invoke(["--type", "visa"], expected=2)
    invoke([], expected=6)
    for old, new in (("9/12/2026", "9/09/2026"), ("9/12/2026", "9/12/2027"),
                     ("rowspan", "other"), ("27 days", ""), ("75%", "70%"),
                     ("69 days", "69 weeks"), ("within 16 days", "within 19 days"),
                     ("From date of approval", "From date of decision"), ("pageModified", "hidden")):
        assert old in text
        invoke([], text.replace(old, new), expected=6)
    invoke([], failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke([], failure=cli.nzfetch.FetchError("unavailable"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke([], failure=limited, expected=4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_times()
        report["checks"].append("national periods, dates, units, errors and outages")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
