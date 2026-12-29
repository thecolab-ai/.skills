#!/usr/bin/env python3
"""Check sessions, daylight saving, venues, partial coverage and errors."""
from contextlib import redirect_stdout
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


def check_fixture():
    page = (FILES / "events.html").read_text(encoding="utf-8")
    detail = (FILES / "show.html").read_text(encoding="utf-8")

    class Clock(cli.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2027, 3, 26, tzinfo=tz)

    def read(*args, pages=(page, detail)):
        with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_text", side_effect=pages):
            return invoke(*args)

    try:
        cli.ZoneInfo(cli.ZONE)
    except cli.ZoneInfoNotFoundError:
        assert read()[0] == 3
        return
    code, data = read("--show", "example")
    assert not code and not data["meta"]["partial"]
    row, = data["results"]
    assert row["title"] == "Example & Friends" and "Group (4+) $10" in row["ticket_prices"]
    assert row["venue_labels"] == ["One Hall (1)", "Two Hall"]
    assert row["venue_schedule"] == ["Thu 25 Mar: 6pm One Hall", "Tue 6 Apr: 7.30pm Two Hall"]
    first, last = row["sessions"]
    assert first["start"] == "2027-03-25T18:00+11:00" and first["date_passed"]
    assert last["start"] == "2027-04-06T19:30+10:00" and last["cancelled"]
    code, data = read("--date", "2027-04-06", "--search", "ENSEMBLE")
    assert not code and data["meta"]["returned_sessions"] == 1
    assert data["results"][0]["sessions"][0]["session_id"] == 12
    for args in (("--date", "2027-02-29"), ("--date", "2028-05-01"), ("--search", "missing"),
                 ("--search", " "), ("--show", "../"), ("--show", "missing")):
        assert read(*args)[0] == 2
    for old, new in (("25 Mar", "35 Mar"), ("6.00PM", "6.60PM"), ("data-sessionID", "data-other"),
                     ("<a href=", "<a hidden href="), ("<strong>", "<strong hidden>")):
        changed = page.replace(old, new, 1) if old != "<a href=" else page.replace(
            '<a href="/browse-shows/example/?session=11', '<a hidden href="/browse-shows/example/?session=11')
        code, data = read(pages=(changed,))
        assert not code and data["meta"]["partial"] and data["meta"]["skipped_sessions"] == 1
    for sid, keep in ((12, 11), (11, 12)):
        start = page.index(f'<a href="/browse-shows/example/?session={sid}"')
        end = page.index("</a>", start) + len("</a>")
        for opening, closing in [("<del>", "</del>"), ("<div hidden>", "</div>")]:
            altered = page[:start] + opening + page[start:end] + closing + page[end:]
            code, data = read(pages=(altered,))
            assert not code and data["meta"]["partial"] and data["meta"]["skipped_sessions"] == 1
            assert [r["session_id"] for r in data["results"][0]["sessions"]] == [keep]
    venue = '<span class="venue">One Hall (1)</span>'
    for hidden in ("", " hidden"):
        wrapped = f'<div class="accordion__toggle-title-row"{hidden}>{venue}</div>'
        code, data = read("--show", "example", pages=(page, detail.replace(venue, wrapped)))
        assert code == (6 if hidden else 0)
    for bad in (page.replace("2027", "2099"), page[:-10], page.replace("11", "12"),
                page.replace("<main", '<a rel="next">Next</a><main')):
        assert read(pages=(bad,))[0] == 6
    for old, new in [("hidden\":false", "hidden\":true"), ("18:00:00", "17:59:00")]:
        code, data = read("--show", "example", pages=(page, detail.replace(old, new, 1)))
        assert not code and data["meta"]["partial"] and data["results"][0]["sessions"] == [last]
    for old, new in [("Test ensemble", "Wrong show"), ("$10 - $20", "<del>$10 - $20</del>")]:
        assert read("--show", "example", pages=(page, detail.replace(old, new)))[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("503"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        code, data = read("--show", "example", pages=(page, exc))
        assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    code, data = invoke()
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    m = data["meta"]
    assert m["returned_shows"] + m["skipped_shows"] == m["total_shows"]
    assert m["returned_sessions"] + m["skipped_sessions"] == m["total_sessions"]
    print(f"[PASS] live {m['returned_shows']} shows, {m['returned_sessions']} sessions, partial={m['partial']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
