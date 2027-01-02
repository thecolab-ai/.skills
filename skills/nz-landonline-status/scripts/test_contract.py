#!/usr/bin/env python3
"""Offline checks: the real page, a quiet page, date wording, failures and the repository contract."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
from contract_test import audit_skill  # noqa: E402

PAGE = (ROOT / "tests/fixtures/landonline.html").read_text(encoding="utf-8")
CLOSED = "Landonline will be unavailable from 10pm Thursday, 24 December 2026 until 9am Tuesday, 5 January 2027."


def call(*args, code=0, page=PAGE, as_json=True, now=(2026, 12, 30, 20)):
    out, err = io.StringIO(), io.StringIO()
    with (patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(out), redirect_stderr(err),
          patch.object(cli.nztime, "now", return_value=datetime(*now, tzinfo=cli.nztime.NZ))):
        got = cli.main([*args, *(["--json"] if as_json else [])])
    assert got == code, (got, out.getvalue(), err.getvalue())
    if not as_json:
        return out.getvalue() + err.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and "status" not in data
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def edit(*pairs):
    page = PAGE
    for old, new in pairs:
        assert old in page, old
        page = page.replace(old, new)
    return page


def spans(wording):
    return [one and one.isoformat(timespec="minutes") for one in cli.window(wording)]


def check_fixtures():
    data = call()
    first, second = data["results"]
    assert first["wording"] == CLOSED and first["phase"] == "in progress" and len(first["shown_in"]) == 3
    assert (first["starts"], first["ends"]) == ("2026-12-24T22:00+13:00", "2027-01-05T09:00+13:00")
    assert "Land record search" in second["wording"] and second["starts"] is second["phase"] is None
    meta = data["meta"]
    assert "Monday to Friday: 6am to 10pm" in meta["normal_hours"] and meta["page_date"] is None and not meta["partial"]
    assert [block["heading"] for block in meta["special_hours"]] == ["2026-27 holiday hours"]
    assert call(now=(2026, 12, 24, 21))["results"][0]["phase"] == "upcoming"
    assert call(now=(2027, 1, 5, 9))["results"][0]["phase"] == "finished"
    text = call(as_json=False)
    assert CLOSED in text and "does not prove that Landonline is working" in text

    # A quiet page is a successful empty answer, and says what it does not prove.
    quiet = edit((CLOSED, ""), ("Land record search will also be unavailable over the holiday period.", ""))
    quiet = re.sub(r"<li><article.*?</article>\s*</li>", "", quiet, flags=re.S)
    data = call(page=quiet)
    assert data["results"] == [] and data["meta"]["total"] == 0 and not data["meta"]["partial"] and data["meta"]["normal_hours"]
    assert "lists no outage" in call(page=quiet, as_json=False)
    no_centre = re.sub(r'<div id="block-linz-website-landonline-messages.*?(?=<h1)', "", quiet, flags=re.S)
    assert call(page=no_centre)["results"] == []

    # A fault typed into the main text without the word "outage" is still a notice.
    for fault in ("Some users are unable to log in to Landonline.", "We are aware of an issue with signing dealings.", "Landonline is running slowly."):
        assert [r["wording"] for r in call(page=quiet.replace('<div class="disclosure-group">', f'<p>{fault}</p><div class="disclosure-group">', 1))["results"]] == [fault]
    # A cancelled or finished outage keeps its dates but is never "in progress" or "upcoming".
    off = "The Landonline outage from 10pm Thursday, 24 December 2026 until 9am Tuesday, 5 January 2027 has been cancelled."
    row = call(page=edit((CLOSED, off)))["results"][0]
    assert row["starts"] and row["phase"] is None and "says this has changed" in call(page=edit((CLOSED, off)), as_json=False)
    # A Message centre in a new layout is not an empty one, with or without its old class names.
    for new in (quiet.replace("landonline-messages", "notices"), quiet):
        call(code=6, page=new.replace("<h2>Message centre</h2>", "<h2>Message centre</h2><div>Landonline is down.</div>"))
    assert call(page=quiet.replace("<h2>Message centre</h2>", "<h2>Message centre</h2><p>There are no messages.</p>"))["results"] == []
    # Notices that could be read still come back beside it.
    odd = re.sub(r"<li><article.*?</article>\s*</li>", "<li>New layout</li>", PAGE, flags=re.S)
    data = call(page=odd)
    assert len(data["results"]) == 2 and data["meta"]["partial"] and "Message centre" in data["meta"]["warnings"][0]

    # Other messages are returned and marked. A message without wording is counted, not dropped quietly.
    extra = ('</article>', '</article><article class="landonline-message"><h3>New form</h3><div class="landonline-message__body">'
             '<p>A new form is ready.</p></div></article><article class="landonline-message"><h3>Oops</h3></article>')
    data = call(page=edit(extra))
    assert [r["about_availability"] for r in data["results"]] == [True, False, True]
    assert data["meta"]["partial"] and "message 3 (Oops)" in data["meta"]["warnings"][0]

    assert spans("from 6pm to 10pm on Saturday 13 February 2027") == ["2027-02-13T18:00+13:00", "2027-02-13T22:00+13:00"]
    assert spans("on Saturday 1 May 2027 from 6.30pm to 10pm") == ["2027-05-01T18:30+12:00", "2027-05-01T22:00+12:00"]
    assert spans("from 10pm Thursday 24 December until 9am Tuesday 5 January 2027") == ["2026-12-24T22:00+13:00", "2027-01-05T09:00+13:00"]
    for vague in ("over the holiday period", "from 7pm Friday 5 March until 6am Monday 8 March", "on Sunday 13 February 2027 from 6pm to 10pm",
                  "from 7pm to 9pm on 3 May 2027 and from 7pm to 9pm on 4 May 2027", "from 10pm to 6pm on 3 May 2027"):
        assert spans(vague) == [None, None], vague

    call("--system", code=2)
    call(code=4, page=cli.nzfetch.Blocked("challenge"))
    call(code=4, page=cli.nzfetch.WrongPage("x answered HTTP 202, which is not a finished reply"))
    call(code=5, page=cli.nzfetch.FetchError("timed out"))
    call(code=6, page=cli.nzfetch.UnexpectedReply("HTTP 404"))
    for page in ("", PAGE[:3000], edit(('id="page-title">Landonline<', 'id="page-title">Sorry<')),
                 quiet.replace("When is Landonline available?", "Hours"), quiet.replace("</ul>", "<li>New layout</li></ul>", 1)):
        call(code=6, page=page)


if __name__ == "__main__":
    report = audit_skill(ROOT)
    if report["ok"]:
        check_fixtures()
        report["checks"].append("outage notice fixtures")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    raise SystemExit(0 if report["ok"] else 1)
