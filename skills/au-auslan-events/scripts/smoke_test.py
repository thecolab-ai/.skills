#!/usr/bin/env python3
"""Check event boundaries, calendar filters and detailed times."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FILES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def reply(page, url=cli.URL):
    return page.encode(), "text/html", url


def check_fixture():
    page = (FILES / "events.html").read_text(encoding="utf-8")
    detail = (FILES / "event.html").read_text(encoding="utf-8")
    past = '<h3>Past Events</h3>'
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(page)):
        code, data = invoke()
        assert not code and data["meta"]["total"] == 2 and not data["meta"]["partial"]
        first, second = data["results"]
        assert first["start_date"] == "2026-12-24" and "Melbourne" in first["location"]
        assert second["start_date"] == "2026-12-31" and second["end_date"] == "2027-01-01"
        assert invoke("--date", "2027-01-01")[1]["results"] == [second]
        assert invoke("--search", "Australia's")[1]["results"] == [first]
        for args in (("--date", "2026-02-29"), ("--date", "2028-05-01"), ("--search", "missing"),
                     ("--search", " "), ("--event", "../"), ("--state", "nz"), ("--event", "nope")):
            assert invoke(*args)[0] == 2
    for hour, expected in [(12, False), (14, None), (18, True)]:
        rows, _ = cli.calendar(page, datetime(2026, 12, 24, hour, tzinfo=timezone.utc))
        assert rows[0]["date_passed"] is expected
    for old, new in (("Thursday", "Friday"), ("December 24", "December 32"),
                     ("<h3><a", "<h3 hidden><a"), ("<h3><a", '<h3 style="text-decoration:line-through"><a'),
                     ("class=\"event-list-grid-description-date\"", 'class="other"')):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(page.replace(old, new, 1))):
            code, data = invoke()
            assert not code and data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
            assert data["results"] == [second]
    empty = (FILES / "empty.html").read_text()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(empty, cli.URL + "nt/")):
        assert invoke("--state", "nt")[0] == 0
    for bad in ("", page[:-10], page.replace("em-events-list", ""), page.replace(past, ""),
                page.replace("<body>", '<body><a rel="next">Next</a>')):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(bad)):
            assert invoke()[0] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply(page), reply(detail, first["url"])]):
        code, data = invoke("--event", first["event"])
        assert not code and data["results"][0]["time_label"] == "5:30 PM"
    for bad in (detail.replace("Carols", "Other"), detail.replace("December 24", "December 31"),
                detail.replace("<i>", "<i hidden>")):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply(page), reply(bad, first["url"])]):
            assert invoke("--event", first["event"])[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("503"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: dates, time labels, partial results and access errors")
    code, data = invoke()
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    m = data["meta"]
    assert m["returned"] + m["skipped_count"] == m["total"]
    print(f"[PASS] live: {m['returned']} events, {m['skipped_count']} skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
