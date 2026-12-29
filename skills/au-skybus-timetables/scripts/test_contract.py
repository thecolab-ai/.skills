#!/usr/bin/env python3
"""Offline route, timetable, notice and transport error checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, RAW, fixture


def invoke(code=0, args=("sunshine", "to", "wed"), page=PAGE, feed=RAW):
    out = io.StringIO()
    with patch.object(cli, "fetch", side_effect=[page, feed]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    old = invoke(page=PAGE.replace("7 days", "valid until 12 May 2020"))
    assert "expired" in old["meta"]["notice"]
    assert invoke()["results"][2]["times"]["SUNSTN"] == "07:18"
    for args in (("bad", "to", "mon"), ("hobart", "in", "mon"), ("avalon", "from", "today")):
        invoke(2, args=args)
    for bad in (PAGE[:-10], PAGE.replace("lbl:", "old:", 1),
                PAGE.replace("Wed", "Dated"), PAGE.replace("</html>", '<a rel="next"></html>')):
        invoke(6, page=bad)
    assert invoke(page=PAGE.replace("7 days", "valid until 31 July 2099"))["meta"]["valid_until"] == "2099-07-31"
    for bad in ("{}", "null", RAW[:-1], RAW.replace("Wed", "Thu"), RAW.replace("to_airport", "from_airport"),
                RAW.replace('"ALL"', '"next"'), RAW.replace('"data"', '"next": 2, "data"')):
        invoke(6, feed=bad)
    for bad in (RAW.replace("06:18", "06:66"), RAW.replace("06:18", ""), RAW.replace("MEL_T1", "other", 1),
                RAW.replace('"201":', '"201": null, "201":'), RAW.replace('"06:18"', 'null')):
        m = invoke(feed=bad)["meta"]
        assert m["partial"] and m["returned"] == 2 and m["skipped"] == ["201"]
    invoke(4, page=cli.nzfetch.Blocked("challenge"))
    assert invoke(4, feed=cli.nzfetch.RateLimited("HTTP 429", retry_after="8"))["error"]["retry_after"] == "8"
    invoke(5, feed=cli.nzfetch.FetchError("timeout"))


def check_empty():
    empty = json.loads(RAW)
    empty["data"].clear()
    invoke(6, feed=json.dumps(empty))
    invoke(6, feed=json.dumps(dict(empty, data=[])))
    invoke(6, feed=json.dumps(dict(empty, req={})))
    invoke(6, feed=json.dumps(dict(empty, error="Unavailable")))


def check_stop_exceptions():
    gap = RAW.replace("06:48", "", 1)
    doc = invoke(feed=gap)
    assert doc["meta"]["returned"] == 3 and not doc["meta"]["partial"]
    assert "no published time" in doc["meta"]["notice"]
    assert doc["results"][0]["times"] == {"SUNSTN": "06:18", "MEL_T4": "", "MEL_T1": "06:51"}
    for bad in (gap.replace("06:51", ""), gap.replace("06:51", "bad"), gap.replace("06:18", "")):
        assert invoke(feed=bad)["meta"]["skipped"] == ["201"]
    out = io.StringIO()
    with patch.object(cli, "fetch", side_effect=[PAGE, gap]), redirect_stdout(out):
        assert cli.main(["sunshine", "to", "wed"]) == 0
    assert "06:18 | — | 06:51" in out.getvalue()
    assert "Sunshine Station (stop 1, pickup)" in out.getvalue()
    with patch.object(cli, "fetch", side_effect=[PAGE, gap.replace("06:51", "")]), redirect_stdout(out):
        assert cli.main(["sunshine", "to", "wed"]) == 0
    assert "Skipped 1 | Run IDs 201" in out.getvalue()


def check_names_and_links():
    args = ("‘Sūnshine Express’", "TO", "Wednesday")
    assert invoke(args=args)["results"] == invoke()["results"]
    path = "/melbourne-city-express/timetable/effective-3-to-9-january-2027/"
    page = PAGE.replace("Sunshine Express", "Melbourne City Express").replace(
        "7 days", f'7 days <a href="{path}">View timetable</a> <a href="/other/">View timetable</a>'
        f'<!-- <a href="{path}">View timetable</a> -->')
    doc = invoke(args=("Melbourne–City Express", "To", "WEDNESDAY"), page=page)
    assert doc["meta"]["upcoming_timetables"] == [cli.BASE + path]
    out = io.StringIO()
    with patch.object(cli, "fetch", side_effect=[page, RAW]), redirect_stdout(out):
        assert cli.main(["melbourne", "to", "wed"]) == 0
    assert cli.BASE + path in out.getvalue()
    invoke(2, args=("Sunshine", "to", "Wedding"))


def check_weekly_menu():
    for bad in (PAGE.replace("</select>", '<option value="2027-01-01">Holiday</option></select>'),
                PAGE.replace(">Wednesday", ' data-travel_date=\'2027-01-01\'>Wednesday'),
                PAGE.replace(">Wednesday", ">Friday")):
        invoke(6, page=bad)


def check_redirects():
    route = cli.BASE + "/sunshine-express/timetable"
    query = cli.urlencode(json.loads(RAW)["req"])
    feed = cli.BASE + "/feed/timetable_ajax.php?"
    for final, success in ((feed + query.replace("%3A", ":"), True), (feed, False),
                           (feed + query.replace("travel_date=&", ""), False)):
        replies = [(PAGE.encode(), "text/html", route), (RAW.encode(), "application/json", final)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            result = cli.lookup(["sunshine", "to", "wed"])
        assert result.get("error", {}).get("code", 0) == (0 if success else 6)


if __name__ == "__main__":
    invoke(6, page=PAGE.replace("</html>", '<a href="?page=2" rel = "nofollow Next">More</a></html>'))
    check_weekly_menu()
    check_stop_exceptions()
    check_names_and_links()
    check_redirects()
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
