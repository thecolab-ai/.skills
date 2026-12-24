#!/usr/bin/env python3
"""Check date ranges and partial calendar data, then read the live terms."""
from pathlib import Path
from unittest.mock import patch

import cli


def fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html").read_text(encoding="utf-8")

    def check(code, reply, *args):
        with patch.object(cli, "fetch", side_effect=[reply]):
            doc = cli.lookup([*args, "--json"])
        assert doc.get("error", {}).get("code", 0) == code, doc
        assert doc["meta"]["retrieved_at"].endswith("Z")
        return doc

    doc = check(0, page)
    assert not doc["meta"]["partial"] and doc["meta"]["events_returned"] == 7
    events = doc["results"][0]["events"]
    assert events[0]["past"] and events[1]["first_date"] is None and events[1]["published_date"] == "TBC"
    assert events[4]["first_date"] == "2020-03-09" and events[4]["last_date"] == "2020-03-13"
    assert events[-1]["outside_term"] and not events[4]["outside_term"]
    assert check(0, page, "--term", "9001")["results"] == doc["results"]
    for value in ("Tuesday 9 March 2020", "Friday 13 March - Monday 9 March 2020",
                  "Monday 31 February 2020", "Monday 9 March 2026", "", "<s>Monday 9 March 2020</s>"):
        broken = page.replace("Monday 9 March - Friday 13 March 2020", value)
        d = check(0, broken)
        assert d["meta"]["partial"] and d["meta"]["skipped"] == ["9001 row 5 Exams"]
        assert d["results"][0]["events"] == events[:4] + events[5:]
    other = page.replace("9001", "9002").replace("One", "Two").replace("one2020", "two2020")
    first = page.split('<h2 id="Past-')[0]
    both = first + other
    assert check(0, both, "--term", "9002")["results"][0]["term"] == "Semester Two"
    d = check(0, both.replace("<table ", "<grid ", 1))
    assert d["meta"]["partial"] and d["results"][0]["code"] == "9002"
    for bad in ("", "9003", "123", "blah"):
        check(2, page, "--term", bad)
    for bad in ("", page[:-10], first + page, page.replace("9001", "8000", 1),
                page.replace("<table ", "<table hidden "), page.replace("</html>", '<a rel="next"></a></html>')):
        check(6, bad)
    check(4, cli.nzfetch.Blocked("challenge"))
    check(5, cli.nzfetch.FetchError("timeout"))
    assert check(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))["error"]["retry_after"] == "120"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture calendar, term filters, ranges, inconsistent dates and outages")
    doc = cli.lookup([])
    code = doc.get("error", {}).get("code", 0)
    if code in (4, 5):
        print("[SKIP]", doc["error"]["message"])
    elif code:
        print("[FAIL]", doc["error"]["message"])
        raise SystemExit(1)
    else:
        assert all(t["code"] and t["events"] for t in doc["results"])
        print("[PASS] live calendar", doc["meta"]["events_returned"], "events")
