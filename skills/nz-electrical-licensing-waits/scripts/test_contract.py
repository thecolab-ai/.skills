#!/usr/bin/env python3
"""Exercise the processing-time parser and the command offline."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixture

nzfetch = cli.ewrb.nzfetch


def invoke(code, *args, body=SAMPLE):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(nzfetch, "fetch_text", side_effect=[body]):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z") and "status" not in doc
    if code:
        assert doc["error"]["code"] == code and doc["results"] == []
    return doc


def change(old, new):
    assert old in SAMPLE, old
    return SAMPLE.replace(old, new, 1)


def regression():
    # A missing applicant heading used to move the overseas licence to the NZ list.
    invoke(6, "--group", "nz", body=change("<h2>Overseas-trained applicants</h2>", ""))
    row = invoke(0, "--group", "ttmra", body=change("1 month", "eleven weeks"))["results"][0]
    assert (row["amount"], row["unit"]) == (11, "weeks")
    winter = invoke(0, body=change("2026-11-10", "2026-07-10"))
    assert winter["meta"]["latest_data"].endswith("+12:00")


def check():
    regression()
    fixture()
    everything = invoke(0)
    assert everything["meta"]["returned"] == 9 and not everything["meta"]["partial"]
    assert everything["meta"]["latest_data"] == "2026-11-10T12:29:59+13:00"
    assert "reopen on Tuesday, 5 January 2027" in everything["meta"]["site_announcement"]
    for group, count in (("nz", 5), ("overseas", 3), ("ttmra", 1)):
        assert invoke(0, "--group", group)["meta"]["returned"] == count
    # American spelling, the Board's abbreviation and singular words all find the licence.
    for text in ("practicing license", "Practising Licence", "PL"):
        assert [r["amount"] for r in invoke(0, "--application", text)["results"]] == [20, 35], text
    assert invoke(0, "--application", "trainee certificate")["results"][0]["amount"] == 40
    missing = invoke(2, "--application", "plumber")
    assert "Trainee Limited Certificates" in missing["error"]["message"]
    for bad in (["--application", " "], ["--application", ""], ["--group", "mars"], ["--page", "2"]):
        invoke(2, *bad)

    # One entry that cannot be read is named, and the others still answer.
    odd = change("NZ Registration Experience pathway: 40 working days", "NZ Registration Experience pathway: currently paused")
    partial = invoke(0, body=odd)
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1 and len(partial["results"]) == 8
    assert partial["meta"]["skipped"][0]["text"].endswith("currently paused")
    assert "currently paused" in invoke(6, "--application", "experience", body=odd)["error"]["message"]
    text = io.StringIO()
    with redirect_stdout(text), patch.object(nzfetch, "fetch_text", side_effect=[odd]):
        assert cli.main([]) == 0
    assert "PARTIAL: 1" in text.getvalue() and "16 weeks once" in text.getvalue()

    ranged = invoke(0, "--group", "ttmra", body=change("1 month", "4 to 6 weeks"))["results"][0]
    assert (ranged["amount"], ranged["amount_high"], ranged["unit"], ranged["timeframe"]) == (4, 6, "weeks", "4 to 6 weeks")
    undated = invoke(0, body=change("article:modified_time", "article:other"))
    assert "latest_data" not in undated["meta"] and "did not say" in undated["meta"]["latest_data_meaning"]
    assert invoke(0, body=change("announcement-text", "other"))["meta"]["site_announcement"] is None

    # Pages that are not the timetable never become an answer.
    for body in ("", "<html><body>Checking your browser</body></html>", SAMPLE.replace("</html>", "").replace("</body>", ""),
                 change("<h1>Application processing timeframes", "<h1>Page not found"), SAMPLE.replace("<li>", "<b>").replace("</li>", "</b>")):
        invoke(6, body=body)
    invoke(6, "--group", "ttmra", body=change("<h2>TTMRA applicants", "<h2>Other applicants").replace("TTMRA", "Other"))
    invoke(4, body=nzfetch.Blocked("challenge"))
    assert invoke(4, body=nzfetch.RateLimited("HTTP 429", retry_after="25"))["error"]["retry_after"] == "25"
    invoke(5, body=nzfetch.FetchError("timed out"))
    invoke(6, body=nzfetch.UnexpectedReply("HTTP 404"))
    err = io.StringIO()
    with redirect_stderr(err), patch.object(nzfetch, "fetch_text", side_effect=[nzfetch.Blocked("challenge")]):
        assert cli.main([]) == 4
    assert "challenge" in err.getvalue() and cli.URL in err.getvalue()


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
