#!/usr/bin/env python3
"""Offline Astor sessions and failure handling."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=tz)


def invoke(*args, expected=0, feed=SAMPLE, failure=None):
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_text", return_value=feed, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    folded = SAMPLE.replace("AKIRA", "AKI\r\n RA")
    match = invoke("--title", "akira", "--date", "2026-12-29", feed=folded)
    assert match["meta"]["returned"] == 1 and match["meta"]["listed"] == 2
    winter = SAMPLE.replace("202612", "202706").replace("2026-12", "2027-06")
    assert invoke(feed=winter)["results"][0]["start"].endswith("+10:00")
    invoke(expected=6, feed=SAMPLE.replace("2026", "2025"))
    for args in [("--title", " "), ("--title", "missing"), ("--date", "2026-12-22"), ("--date", "2026-12-30")]:
        invoke(*args, expected=2)
    for old, new in [("END:VCALENDAR", ""), ("END:VEVENT", ""), ("SUMMARY:", "NAME:"),
                     ("DTSTART", "FIRST"), ("PT138M", "PT0H"), ("Australia/Melbourne", "UTC"),
                     ("END:VEVENT", "STATUS:CANCELLED\r\nEND:VEVENT")]:
        invoke(feed=SAMPLE.replace(old, new), expected=6)
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


if __name__ == "__main__":
    main()
