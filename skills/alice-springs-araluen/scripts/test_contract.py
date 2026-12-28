#!/usr/bin/env python3
"""Exercise date identity, pricing context and partial listings offline."""
import io
from contextlib import redirect_stdout
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
F = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text())
CARDS = [F["card"].format(number=i, flag="views-row-last" if i == 3 else "", day=d, slug=s, genre=g, title=t)
         for i, (d, s, g, t) in enumerate(F["events"], 1)]
PAGE = f'<html><link rel="canonical" href="{cli.URL}" /><div class="grid-view">' + "".join(CARDS) + "</div></html>"
FIELDS = [F["field"].format(name=n, heading=h, body=b) for n, h, b in F["fields"]]
DETAIL = f'<html><link rel="canonical" href="{cli.URL}/early" /><h1>Early Show</h1>' + "".join(FIELDS) + "</html>"


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2027, 3, 12, 23, tzinfo=tz)


def check(*args, page=PAGE, detail=DETAIL, code=0):
    replies = iter([page, detail])

    def fetch(url, **kwargs):
        body = next(replies)
        if isinstance(body, Exception):
            raise body
        return body.encode(), "text/html", url

    with patch.object(cli, "datetime", Clock), patch.object(cli.time, "sleep") as pause, \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        data = cli.lookup(args)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"].startswith(cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if "--event" in args and not code:
        pause.assert_called_once_with(10)
    return data


def check_literal_search():
    page = PAGE.replace("Early Show", "Early Show? (10am)").replace("Late Show", "Late | Show")
    for query, slug in (("?", "early"), ("/", "early"), ("|", "late")):
        assert [r["slug"] for r in check("--find", query, page=page)["results"]] == [slug]
    assert check("--find", "Ēarly Show [10am]", page=page)["results"][0]["slug"] == "early"


def check_pagination():
    more = '<a href="?category=1&amp;page=2">More</a>'
    check(page=PAGE.replace("</html>", more + "</html>"), code=6)
    check("--event", "early", detail=DETAIL.replace("</html>", more + "</html>"), code=6)


def check_detail_failure():
    check("--event", "early", detail="<p>Service unavailable</p>" + DETAIL, code=6)
    down = check("--event", "early", detail=cli.nzfetch.FetchError("timeout"), code=5)
    assert down["meta"]["returned"] == 0 and down["results"] == []


def check_listing_changes():
    check_literal_search()
    check_pagination()
    check_detail_failure()
    # Attributes outside the class do not change the numbered grid.
    decorated = PAGE.replace('<div class="views-row ', '<div data-kind="event" class="views-row ')
    decorated = decorated.replace('views-row-last">', 'views-row-last" id="final">')
    assert check(page=decorated)["results"] == check()["results"]
    page = PAGE.replace("Early Show", "Early Show? (10am School Session)")
    assert check("--find", "Ēarly—Show 10am", page=page)["results"][0]["slug"] == "early"
    assert check("--find", "theatre children")["results"][0]["slug"] == "early"
    check("--find", "?! | ", code=2)
    extra = (
        '<p><a>Ticketing Policy</a></p><p>Online until noon.<br />Box office after noon.</p>'
        '<h3>Accessibility</h3><p><img alt="wheelchair" /></p>'
        '<h3><strong>Relaxed Performance</strong></h3><p>Both shows.</p>'
        '<h3>Social Story</h3><p>Available in print.</p>'
        '<h3>Warning</h3><p>Flashing lights.</p>'
    )
    detail = DETAIL.replace("<h3>Seating", extra + "<h3>Seating")
    conditions = check("--event", "early", detail=detail)["results"][0]["conditions"]
    assert conditions["Ticketing Policy"] == ["Online until noon.", "Box office after noon."]
    assert conditions["Accessibility"] == ["wheelchair"]
    assert conditions["Relaxed Performance"] == ["Both shows."]
    assert conditions["Social Story"] == ["Available in print."]
    assert conditions["Warning"] == ["Flashing lights."] and conditions["Booking Fee"] == ["$2 per transaction"]
    # One damaged card still has a numbered wrapper. Missing wrappers are a broken grid.
    damaged = PAGE.replace("event-grid", "unfamiliar", 1)
    data = check(page=damaged)
    assert [r["slug"] for r in data["results"]] == ["early", "late"]
    assert data["meta"]["skipped_count"] == 1 and data["meta"]["skipped"][0]["title"] == "Art & Country"
    check("--find", "Art", page=damaged, code=6)
    missing = check(page=PAGE.replace("Early Show", ""))
    assert missing["meta"]["skipped"][0]["slug"] == "early"
    check(page=PAGE.replace("views-row-2", "views-row-2 views-row-last"), code=6)
    check(page="Service unavailable" + PAGE, code=6)
    check(page=PAGE.replace("</html>", '<a href="?page=2">More</a></html>'), code=6)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", cli.URL + "/")):
        assert cli.lookup([])["error"]["code"] == 6


def checks():
    empty = (SKILL / "tests/fixtures/empty.html").read_text()
    check(page=PAGE.replace("".join(CARDS), ""), code=6)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
            empty.encode(), "text/html", cli.URL + "?event-category=99999")):
        assert cli.lookup([])["error"]["code"] == 6
    check(page="<!--" + empty + "-->", code=6)
    for flags in (["--json"], []):
        args = [] + flags
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.URL)), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No events listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    check(page=empty.replace("</div>", "Unavailable</div>"), code=6)
    check(page="Under maintenance" + empty, code=6)
    check(page=empty.replace("</html>", CARDS[0] + "</html>"), code=6)
    check(page=empty.replace("</html>", "<a rel=next>Next</a></html>"), code=6)
    check(page=PAGE.replace("event-grid", "listing"), code=6)
    check("--find", "absent", page=PAGE.replace("Early Show", ""), code=6)
    rows = check()["results"]
    assert rows[0]["title"] == "Art & Country" and not rows[2]["genre"]
    assert check("--find", "Éarly–Show")["results"] == rows[1:2]
    assert check("--find", "SHOW")["results"] == rows[1:]
    assert check("--find", "children")["results"] == rows[1:2]
    data = check("--event", "early")
    event = data["results"][0]
    assert event["prices"] == ["Students", "$25", "One teacher free per 10 students"]
    assert event["conditions"] == {"Seating": ["School groups only"], "Booking Fee": ["$2 per transaction"]}
    for tag, expected in (('<img alt="PG" />', ["PG"]), ("<img width='40' alt='G' />", ["G"]),
                          ("<strong>All ages</strong>", ["All ages"]), ('<img alt=" " />', None),
                          ('<img src="local.png">', None)):
        variant = DETAIL.replace("<h3>Seating", "<h3>Rating</h3><p>" + tag + "</p><h3>Seating")
        parsed = check("--event", "early", detail=variant)["results"][0]
        assert parsed["conditions"]["Rating"] == expected, parsed["conditions"]
    assert event["first_date"] == "2027-03-12" and not event["ended"] and event["location"] is None
    assert event["times"] == ["10am", "Duration", "60 minutes"]
    assert data["meta"]["source_url"] == rows[1]["url"]
    missing = check("--event", "early", detail=DETAIL.replace(FIELDS[2], ""))
    assert missing["meta"]["unknown_fields"] == ["prices", "location"]
    art = DETAIL.replace("/early", "/art").replace("Early Show", "Art &amp; Country")
    art = art.replace("Friday 12 March 2027", "Friday 14 August 2026 - Thursday 31 December 2026")
    assert check("--event", "art", detail=art)["results"][0]["ended"]
    for args in (("--event", "unknown"), ("--event", "../"), ("--find", " "), ("--find", "missing")):
        check(*args, code=2)
    for bad in (PAGE.replace("14 Aug", "30 Feb"), PAGE.replace("/late", "/early"), PAGE.replace("Early Show", "")):
        partial = check(page=bad)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert len(partial["results"]) == 2 and partial["meta"]["listed"] == 3
    for bad in ("", PAGE[:-8], PAGE.replace("<html>", '<html><link rel="next">'), PAGE.replace(CARDS[1], ""),
                PAGE.replace("event-date", "unknown"), PAGE.replace("views-row-last", "")):
        check(page=bad, code=6)
    for bad in (DETAIL[:-8], DETAIL.replace("Friday", "Monday"), DETAIL.replace("/early", "/late"),
                DETAIL.replace("Early Show", "Late Show"), DETAIL.replace("12 March", "19 March"),
                DETAIL.replace("Prices", "Other"), DETAIL.replace("Booking Fee</h3>", "Booking Fee</h4>")):
        check("--event", "early", detail=bad, code=6)
    check(page=cli.nzfetch.RateLimited("429"), code=4)
    check("--event", "early", detail=cli.nzfetch.Blocked("403"), code=4)
    check(page=cli.nzfetch.FetchError("timeout"), code=5)


def check_smoke_reporting():
    import smoke_test
    with patch.object(cli, "fetch", return_value=PAGE), redirect_stdout(io.StringIO()) as out, \
            patch.object(smoke_test, "checks") as fixtures, \
            patch.object(smoke_test, "check_listing_changes") as changes:
        assert smoke_test.main() == 0
    fixtures.assert_called_once()
    changes.assert_called_once()
    assert "[PASS] fixture:" in out.getvalue() and "[PASS] live:" in out.getvalue()


if __name__ == "__main__":
    check_listing_changes()
    checks()
    check_smoke_reporting()
    raise SystemExit(run_contract_test(SKILL))
