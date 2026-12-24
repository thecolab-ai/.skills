#!/usr/bin/env python3
"""Offline cinema schedule checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(out), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24, tzinfo=cli.nztime.NZ)):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    for args in (["unknown"], ["cuba", "--date", "2026-12-23"], ["cuba", "--date", "2026-12-25"],
                 ["cuba", "--film", "  "], ["cuba", "--film", "none"], ["cuba", "--date", "bad"]):
        invoke(SAMPLE, 2, *args)
    previous = ('<div class="schedule-date-heading day" data-ts="1797937200" data-index="0" > '
                '<div class="schedule-weekday-label"> Wed </div> '
                '<div class="schedule-daydate-label"> 23 </div> '
                '<div class="schedule-monthdate-label"> Dec </div> </div>')
    old = SAMPLE.replace('data-index="0"', 'data-index="1"')
    old = old.replace('<div class="schedule-date-heading ', previous + '<div class="schedule-date-heading ')
    extra = '<div class="schedule-day prev" id="prev" data-ts="1797937200" data-index="0"></div>'
    old = old.replace('<div class="schedule-day ', extra + '<div class="schedule-day ')
    rollover = invoke(old, 0, "cuba")
    assert "Stale" in rollover["meta"]["warning"] and rollover["results"] == invoke(SAMPLE, 0, "cuba")["results"]
    invoke("", 6, "cuba")
    invoke(SAMPLE, 6, "petone")
    invoke(SAMPLE, 0, "cuba", "--date", "2026-12-24", "--film", "EXAMPLE")
    for old, new in (("12:00pm", "12:00am"), ("1798023600", "1797937200"), ("Thu", "Fri"),
                     ('data-film="42"', 'data-film="12"'), ('data-venue="2"', 'data-venue="1"'),
                     ("1798066800", "1798153200"), ("data-index", "col"), ("data-cinema", "screen"),
                     ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>')):
        assert old in SAMPLE
        invoke(SAMPLE.replace(old, new), 6, "cuba")
    link = SAMPLE[SAMPLE.index('<a class="weekSchedule'):SAMPLE.index("</a>", SAMPLE.index("12:00pm")) + 4]
    bare = SAMPLE.replace(link, "12:00pm")
    assert invoke(bare, 0, "cuba")["results"] == invoke(SAMPLE, 0, "cuba")["results"]
    damaged = bare[bare.index('<div id="session-1"'):bare.index("12:00pm") + 7] + " </div> </div>"
    mixed = SAMPLE.replace('<div id="session-1"', damaged.replace("session-1", "session-2").replace(
        "12:00pm", "unknown") + '<div id="session-1"')
    assert invoke(mixed, 0, "cuba")["meta"]["skipped_count"] == 1
    invoke(mixed, 6, "cuba", "--film", "none")
    refusal = cli.nzfetch.UnexpectedReply("HTTP 405")
    refusal.status = 405
    invoke(refusal, 4, "cuba")
    invoke(cli.nzfetch.Blocked("403"), 4, "cuba")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "cuba")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke(limited, 4, "cuba")["error"]["retry_after"] == "15"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
