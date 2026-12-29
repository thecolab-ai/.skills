#!/usr/bin/env python3
"""Offline programme checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, DETAIL, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args, detail=DETAIL):
    out = io.StringIO()
    with patch.object(cli, "fetch", side_effect=[page, detail]), redirect_stdout(out), patch.object(cli.time, "sleep"), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24, tzinfo=cli.nztime.NZ)):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def ambiguous_cards():
    second = SAMPLE[SAMPLE.index("<a "):SAMPLE.index("<h6")]
    conflict = second.replace("Example Show", "Other Show")
    page = SAMPLE.replace("<h6", conflict + "<h6")
    invoke(page, 6, "--show", "example")
    safe = second.replace("example/", "safe/").replace("Example Show", "Safe Show")
    doc = invoke(page.replace("<h6", safe + "<h6"), 0)
    assert [r["show"] for r in doc["results"]] == ["safe"]
    assert doc["meta"]["skipped"] == ["Example Show", "Other Show"]


def empty_condition():
    data = invoke(SAMPLE, 0, "--show", "example", detail=DETAIL.replace("per person", ""))
    assert data["results"][0]["tickets"][0]["condition"] is None


def checks():
    import re
    footer = ('<div><a href="tel:03%20000%200000"><span>03 000 0000</span></a>'
              '<div><span><p>1 Example Street, Nelson 7000</p></span></div></div>')
    contact = SAMPLE.replace("</html>", footer + "</html>")
    meta = invoke(contact, 0)["meta"]
    assert meta["box_office_phone"] == "03 000 0000" and meta["venue_address"] == "1 Example Street, Nelson 7000"
    assert invoke(contact.replace("tel:03", "tel:09"), 0)["meta"]["box_office_phone"] is None
    invoke(SAMPLE + '<link rel="nofollow next" href="/part2">', 6)
    invoke(SAMPLE.replace("</html>", '<a href="?paged=2">Next</a></html>'), 6)
    invoke(SAMPLE, 6, "--show", "example", detail=DETAIL + '<link rel="nofollow next" href="/part2">')
    notice = re.sub("<a .*?</a>", "", SAMPLE, flags=re.S)
    invoke("<!--" + notice + "-->", 6)
    invoke(notice.replace("Summer closure", "Service unavailable"), 6)
    empty = invoke(re.sub("<a .*?</a>", "", SAMPLE, flags=re.S), 0)
    assert not empty["results"] and "No shows listed" in empty["meta"]["warning"]
    invoke(re.sub("<a .*?</a>", "", SAMPLE, flags=re.S), 6, "--show", "example")
    title = SAMPLE.replace("Example Show", "Tāne – A Fool’s Journey")
    assert invoke(title, 0, "--find", "Tane - A Fools")["results"][0]["show"] == "example"
    invoke(title, 2, "--find", " ’ ")
    invoke(title, 2, "--find", "absent")
    extra = SAMPLE[SAMPLE.index("<a "):SAMPLE.index("<h6")].replace("example/", "second/")
    page = SAMPLE.replace("<h6", extra.replace("Example Show", "Bad Date").replace("Sep", "?") + "<h6")
    partial = invoke(page, 0)
    assert partial["meta"]["total"] == 2 and partial["meta"]["skipped"] == ["Bad Date"]
    assert [r["show"] for r in partial["results"]] == ["example"]
    invoke(page, 6, "--show", "second")
    invoke(page, 6, "--find", "Bad Date")
    invoke("<html><h6>Our box office is open: weekdays</h6></html>", 6)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            (SAMPLE.encode(), "text/html", cli.ROOT.rstrip("/")),
            (DETAIL.encode(), "text/html", cli.ROOT)]), patch.object(cli.time, "sleep"), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--show", "example", "--json"]) == 6
        assert "Redirected" in json.loads(out.getvalue())["error"]["message"]
    invoke(SAMPLE, 2, "--show", "missing")
    invoke(SAMPLE, 2, "--show", "../")
    data = invoke(SAMPLE, 0, "--show", "example")
    styled = DETAIL.replace("oxy-dynamic-list", "tickets oxy-dynamic-list featured")
    assert invoke(SAMPLE, 0, "--show", "example", detail=styled)["results"] == data["results"]
    blank = re.sub(r"(?<=Show Times</h6>).*?(?=<h6>Duration)", "", DETAIL, flags=re.S)
    partial = invoke(SAMPLE, 0, "--show", "example", detail=blank)
    assert partial["results"][0]["tickets"] and "No show times" in partial["meta"]["warning"]
    blank = re.sub(r'(?<=class="oxy-dynamic-list">).*?(?=</div><div>Service fees)', "", DETAIL, flags=re.S)
    partial = invoke(SAMPLE, 0, "--show", "example", detail=blank)
    assert partial["results"][0]["times"] and "No ticket prices" in partial["meta"]["warning"]
    both = blank.replace(DETAIL.split("Show Times</h6>")[1].split("<h6>Duration")[0], "")
    empty = invoke(SAMPLE, 0, "--show", "example", detail=both)
    assert empty["results"][0]["times"] == empty["results"][0]["tickets"] == []
    invoke(SAMPLE, 6, "--show", "example", detail=both.replace("oxy-dynamic-list", "other"))
    assert data["meta"]["source_url"].endswith("/event/example/")
    assert data["meta"]["returned"] == 1 and data["meta"]["paging_complete"]
    past = SAMPLE.replace("2027", "2024")
    assert invoke(past, 0)["results"][0]["past_date"]
    invoke(past, 6, "--show", "example")
    for old, new in (("</html>", ""), ("2027", "unknown"), ("/example/", "/wrong/"),
                     ("</html>", '<a rel="next">Next</a></html>')):
        assert old in SAMPLE
        invoke(SAMPLE.replace(old, new, 1), 6)
    for old, new in (("EventScheduled", "EventCancelled"), ("2027-09-18", "2027-09-19"),
                     ("Example Show", "Another show"), ("show-ticket-type", "seat")):
        assert old in DETAIL
        invoke(SAMPLE, 6, "--show", "example", detail=DETAIL.replace(old, new))
    for old in ("30.50", "show-ticket-type", "show-ticket-price"):
        changed = DETAIL.replace(old, "unknown", 1).replace("<span>7pm</span>", "")
        data = invoke(SAMPLE, 0, "--show", "example", detail=changed)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 2
        assert "Thursday" in data["meta"]["skipped"][0] and "ticket 1" in data["meta"]["skipped"][1]
        row, = data["results"]
        assert row["times"] == [{"label": "Saturday", "time": "8pm"}]
        assert [r["ticket"] for r in row["tickets"]] == ["Under 2"] and row["fee_note"] == "Service fees apply"
    refusal = cli.nzfetch.UnexpectedReply("HTTP 405")
    refusal.status = 405
    assert "home" in invoke(refusal, 4, "--json")["error"]["message"]
    invoke(cli.nzfetch.Blocked("403"), 4, "--json")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "--json")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke(limited, 4, "--json")["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    ambiguous_cards()
    empty_condition()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
