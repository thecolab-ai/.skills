#!/usr/bin/env python3
"""Offline checks for dates, visibility, missing data and pagination."""
from copy import deepcopy
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch


import cli
from contract_test import run_contract_test

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
RANGE = ["--from", "2027-01-01", "--to", "2027-02-28"]


class Clock(datetime):
    @classmethod
    def now(cls, tz):
        return cls(2026, 12, 24, tzinfo=tz)


def check(pages, *args, code=0, final=None):
    if isinstance(pages, Exception):
        pages = [pages]
    replies = iter(pages)

    def fetch(url, **kwargs):
        data = next(replies)
        if isinstance(data, Exception):
            raise data
        return json.dumps(data).encode(), "application/json", final or url

    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        doc = cli.lookup([*RANGE, *args])
    assert doc["meta"]["source_url"] and doc["meta"]["retrieved_at"].endswith("Z")
    assert doc.get("error", {}).get("code", 0) == code, doc
    if code:
        assert not doc["results"]
    return doc


def fixtures():
    games, track = check([SAMPLE])["results"]
    assert games["start"] == "2027-01-08T08:00:00+13:00" and games["venue"] is None
    assert track["end"] == "2027-02-21" and track["city"] == "Christchurch"
    assert check([SAMPLE], "--search", "nga–puna")["results"] == [track]
    assert check([SAMPLE], "--search", "junior")["results"] == [games]


def check_locations():
    data = deepcopy(SAMPLE)
    games, track = data["events"]
    games["description"] = "<p><strong>The Games will be held at Example Park in Whangārei.</strong></p>"
    row, = check([data], "--search", "Whangarei")["results"]
    assert row["location_note"] == "Example Park in Whangārei" and row["city"] is row["venue"] is None
    games["description"] = "<p><strong>Games<br />\n</strong>Dunedin | 13 &amp; 14 February<br />Entries</p>"
    row, = check([data], "--search", "Dunedin")["results"]
    assert row["location_note"] == "Dunedin | 13 & 14 February"
    games["description"] = ("<p>EVENT UPDATE: Original race cancelled.</p>"
                            "<p>Now part of the event at Test Park in Wellington on Sat 27 Feb 2027.<br />"
                            '<a href="/">Details</a></p>')
    row, = check([data], "--search", "Wellington")["results"]
    assert row["location_note"] == "Test Park in Wellington"
    games["description"] = "<p><b>Games </b>– Timaru (January 8<sup>th</sup> – 10<sup>th</sup>)</p>"
    row, = check([data], "--search", "Timaru")["results"]
    assert row["location_note"] == "Timaru"
    for desc in ("<p>Last year the games took place in Dunedin.</p>",
                 "<p><del>Dunedin | 13 February</del></p>", "<p>Dunedin | 13 February"):
        games["description"] = desc
        check([data], "--search", "Dunedin", code=2)
    track["venue"].update(address="42 Test Road, Hamilton", country="New Zealand")
    track["venue"].pop("city")
    track["title"] = "Track &#038; Field"
    for term in ("Hamilton", "New Zealand", "track and field", "track & field"):
        row, = check([data], "--search", term)["results"]
        assert row["address"] == "42 Test Road, Hamilton" and row["country"] == "New Zealand"
        assert row["city"] is None and row["title"] == "Track & Field"
    games["description"] = "<p>Dunedin | 13 February</p>"
    with patch.object(cli, "lookup", return_value=check([data])), redirect_stdout(io.StringIO()) as out:
        assert cli.main(RANGE) == 0
    assert "Location from description: Dunedin | 13 February" in out.getvalue()
    assert "Address: 42 Test Road, Hamilton, New Zealand" in out.getvalue()
    track["venue"]["country"] = ["bad"]
    assert check([data])["meta"]["skipped"] == ["row 2 ID 15659"]


def check_substrings():
    # Match the end of "Island" even though "and" is also an alias for "&".
    games, = check([SAMPLE], "--search", "and Colgate")["results"]
    assert games["id"] == 14579
    data = deepcopy(SAMPLE)
    data["events"][0]["title"] = "Allan and Sylvia Potts Classic"
    for query in ("Allan an", "Allan & Sylvia"):
        assert check([data], "--search", query)["results"][0]["id"] == 14579


def check_blank_venue_fields():
    data = deepcopy(SAMPLE)
    data["events"][1]["venue"].update(address="  ", country="\t")
    track, = check([data], "--search", "Ngā Puna Wai")["results"]
    assert track["address"] is track["country"] is None


def tests():
    fixtures()
    check_substrings()
    check_blank_venue_fields()
    check_locations()
    from nztime import NZ
    assert cli.NZ is NZ
    check([SAMPLE], "--search", "missing", code=2)
    reply = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    dates = ["--from", "2031-02-11", "--to", "2031-02-11"]
    empty = check([reply], *dates)
    check([reply], *dates, code=6, final=cli.API)
    check([reply], *dates, code=6, final=cli.API + "?page=1")
    check([dict(reply, error="unavailable")], *dates, code=6)
    check([reply], *dates, final=cli.API + "/?page=1&per_page=25&end_date=2031-02-11&start_date=2031-02-11")
    assert empty["results"] == [] and "No events listed" in empty["meta"]["note"]
    check([dict(SAMPLE, events=[])], code=6)
    for args in [["--search", "\u0304"], ["--to", "2026-12-31"], ["--from", "wrong"], ["--to", "2030-01-01"]]:
        check([], *args, code=2)
    for field in [dict(title=""), dict(timezone="Australia/Sydney"), dict(start_date="2027-01-07 08:00:00"),
                  dict(hide_from_listings=True), dict(modified_utc="2099-01-01 00:00:00"), dict(categories=[{}])]:
        data = deepcopy(SAMPLE)
        data["events"][0].update(field)
        m = check([data])["meta"]
        assert m["returned"] == 1 and m["partial"] and m["skipped"] == ["row 1 ID 14579"]
        check([data], "--search", "Games", code=6)
    repeated = dict(SAMPLE, events=[SAMPLE["events"][0]] * 2)
    assert check([repeated])["meta"]["skipped_count"] == 1
    for data in [None, [], {}, dict(SAMPLE, total=3), dict(SAMPLE, next_rest_url="bad"),
                 dict(SAMPLE, rest_url=SAMPLE["rest_url"].replace("2027", "2025"))]:
        check([data], code=6)
    with patch.object(cli, "SIZE", 1):
        url = SAMPLE["rest_url"].replace("per_page=25", "per_page=1")
        first = dict(SAMPLE, events=SAMPLE["events"][:1], rest_url=url, total_pages=2, next_rest_url=url.replace("?page=1", "?page=2"))
        second = dict(SAMPLE, events=SAMPLE["events"][1:], rest_url=url.replace("?page=1", "?page=2"), total_pages=2)
        assert check([first, second])["meta"]["pages"] == 2
        previous = url.replace("?page=1&", "?")
        assert check([first, dict(second, previous_rest_url=previous)])["meta"]["pages"] == 2
        check([first, first], code=6)
        check([dict(first, next_rest_url="page2"), second], code=6)
        check([dict(first, next_rest_url=url), second], code=6)
        check([first, dict(second, previous_rest_url=url.replace("2027", "2024"))], code=6)
        check([first, reply], code=6)
        check([first, dict(second, total=1)], code=6)
        check([first, cli.nzfetch.FetchError("timeout")], code=5)
    check(cli.nzfetch.Blocked("403"), code=4)
    limited = check(cli.nzfetch.RateLimited("429", retry_after="45"), code=4)
    assert limited["error"]["retry_after"] == "45"


def check_api_errors():
    from io import StringIO

    def response(url, **options):
        body = {"code": "rest_error", "message": "Service error", "data": {"status": status}}
        return json.dumps(body).encode(), "application/json", url

    for status, expected in ((429, 4), (403, 4), (503, 5), (400, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response), redirect_stdout(StringIO()) as out:
            assert cli.main([*RANGE, "--json"]) == expected, out.getvalue()
        assert json.loads(out.getvalue())["error"]["code"] == expected


if __name__ == "__main__":
    check_api_errors()
    tests()
    raise SystemExit(run_contract_test(ROOT))
