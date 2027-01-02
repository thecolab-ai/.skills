#!/usr/bin/env python3
"""Offline parser tests against stored fixtures, then one bounded live check."""
import io
import json
import re
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


CLOCK = None  # set to an ISO time to test at that moment


class Fixed(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime.fromisoformat(CLOCK).astimezone(tz)


def clock():
    return patch.object(cli, "datetime", Fixed) if CLOCK else nullcontext()


def ask(*argv, pages, code=0):
    """Run the CLI with every request answered from `pages` (address to text, exception or function of the request)."""
    def reply(url, **sent):
        found = pages[url]
        if isinstance(found, Exception):
            raise found
        return found(sent) if callable(found) else found
    out = io.StringIO()
    with clock(), patch.object(cli.nzfetch, "fetch_text", side_effect=reply), redirect_stdout(out), redirect_stderr(io.StringIO()):
        got = cli.main([*argv, "--json"])
    data = json.loads(out.getvalue())
    assert got == code, (argv, got, data.get("error"))
    assert data["meta"]["source_url"] and data["meta"]["publisher"] and data["meta"]["retrieved_at"].endswith("Z")
    assert "status" not in data
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_failures(pages, *argv):
    """Blocks, outages, a moved page and damaged replies are errors, never empty answers."""
    first = next(iter(pages))
    errors = cli.nzfetch
    limited = ask(*argv, pages={**pages, first: errors.RateLimited("HTTP 429", retry_after="50")}, code=4)
    assert limited["error"]["retry_after"] == "50"
    ask(*argv, pages={**pages, first: errors.Blocked("HTTP 403")}, code=4)
    ask(*argv, pages={**pages, first: errors.FetchError("timed out")}, code=5)
    ask(*argv, pages={**pages, first: errors.UnexpectedReply("HTTP 404")}, code=6)
    for damaged in ("", "<html><body>Something else</body></html>", "[]", "{}"):
        ask(*argv, pages={**pages, first: damaged}, code=6)


CLOCK = "2026-12-29T23:00:00+13:00"
DECEMBER, FEBRUARY = (f"{cli.INDEX}/{month}-route-14-extra-buses" for month in ("december-2026", "february-2027"))


def check_fixtures():
    index = fixture("index.html").replace("january-2027", "january-2027-old")
    pages = {cli.INDEX: index, DECEMBER: fixture("december.html"), FEBRUARY: fixture("february.html")}

    day = ask("days", "--date", "2026-12-04", pages=pages)
    assert day["results"] == [{
        "date": "2026-12-04", "ships": [{"name": "Carnival Splendor", "expected_busiest_day": False}], "extra_buses": True,
        "port_chalmers_to_city": ["08:20", "08:35", "08:50", "09:05", "09:20", "09:35", "09:50"],
        "city_to_port_chalmers": ["13:38", "13:55", "14:08", "14:25", "14:38", "14:55", "15:08"], "page_updated": "2026-11-01", "page_url": DECEMBER}]
    assert day["meta"]["source_url"] == DECEMBER and day["meta"]["latest_data"] == "2026-11-01"
    noon = ask("days", "--date", "2026-12-14", pages=pages)["results"][0]["port_chalmers_to_city"]
    assert noon[-2:] == ["12:05", "12:20"]
    print("[PASS] fixture times in both directions, before and after noon")

    shared = ask("days", "--date", "2027-02-08", pages=pages)["results"]
    assert len(shared) == 1 and [ship["name"] for ship in shared[0]["ships"]] == ["Anthem of the Seas", "Noordam"]
    assert all(ship["expected_busiest_day"] for ship in shared[0]["ships"]) and len(shared[0]["port_chalmers_to_city"]) == 10
    assert len(ask("days", "--date", "2026-12-12", pages=pages)["results"]) == 3
    later = ask("days", "--ship", "royal", "--extra-only", pages=pages)
    assert [row["date"] for row in later["results"]] == ["2026-12-31", "2027-02-16"]
    print("[PASS] fixture two ships share one set of buses, and ships from today on")

    quiet = ask("days", "--date", "2026-12-05", pages=pages)
    assert quiet["results"] == [] and "no such ship visit" in quiet["meta"]["notes"][1]
    gap = ask("days", "--from", "2026-12-30", "--to", "2027-02-02", pages=pages)
    assert gap["meta"]["months_not_published"] == ["January 2027"] and len(gap["results"]) == 5
    ask("days", "--date", "2027-03-05", pages=pages, code=2)
    ask("days", "--ship", "Titanic", pages=pages, code=2)
    ask("days", "--from", "2027-02-02", "--to", "2027-02-01", pages=pages, code=2)
    ask("days", "--date", "2026-12-04", "--to", "2026-12-06", pages=pages, code=2)
    assert [row["month"] for row in ask("months", pages=pages)["results"]] == ["2026-12", "2027-02"]
    away = ask("days", "--date", "2026-12-31", "--ship", "Carnival", pages=pages)
    assert away["results"] == [] and "2026-12-04" in str(away["meta"]["notes"]) and "Royal Princess" in str(away["meta"]["notes"])
    print("[PASS] fixture quiet day, unpublished month, unknown ship and a known ship on another day")

    odd = pages[DECEMBER].replace("8:20 AM", "8:20 AM or later", 1).replace("31 Dec 26", "31 Dec 27")
    part = ask("days", "--from", "2026-12-01", "--to", "2026-12-31", pages={**pages, DECEMBER: odd})
    assert part["meta"]["partial"] and [one["record"] for one in part["meta"]["skipped"]] == ["4 Dec 26 | Carnival Splendor", "31 Dec 27 | Royal Princess"]
    assert len(part["results"]) == 12
    ask("days", "--from", "2026-12-01", "--ship", "Noordam",
        pages={**pages, FEBRUARY: cli.nzfetch.FetchError("timed out")}, code=5)
    ask("days", "--from", "2026-12-01", "--ship", "Anthem", "--to", "2027-02-01",
        pages={**pages, DECEMBER: cli.nzfetch.FetchError("timed out")}, code=5)
    down = ask("days", pages={**pages, FEBRUARY: cli.nzfetch.FetchError("timed out")})
    assert down["meta"]["partial"] and down["meta"]["skipped"][0]["record"] == "February 2027 table" and len(down["results"]) == 3
    ask("days", "--date", "2027-02-08", pages={**pages, FEBRUARY: cli.nzfetch.FetchError("timed out")}, code=5)
    ask("days", "--date", "2026-12-04", pages={**pages, DECEMBER: pages[DECEMBER].replace("City to Port Chalmers", "Return")}, code=6)
    ask("days", "--date", "2026-12-05", pages={**pages, DECEMBER: re.sub(r"(\d) Dec 26", r"\1 December 2026", pages[DECEMBER])}, code=6)
    hidden = ask("days", "--date", "2026-12-04", pages={**pages, DECEMBER: odd})
    assert hidden["results"] == [] and hidden["meta"]["partial"] and "could not be read" in str(hidden["meta"]["notes"])
    check_failures(pages, "days")
    print("[PASS] fixture odd rows, a month that fails, blocks and outages")

def live(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        cli.main([*argv, "--json"])
    return json.loads(out.getvalue())


if __name__ == "__main__":
    check_fixtures()
    CLOCK = None
    result = live("months")
    if "error" not in result:
        result = live("days", "--from", result["results"][-1]["month"] + "-01")
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
    else:
        assert "error" not in result, result["error"]
        assert result["results"] and all(row["ships"] and row["extra_buses"] == bool(row["port_chalmers_to_city"] or row["city_to_port_chalmers"]) for row in result["results"])
        print("[PASS] live newest month,", len(result["results"]), "visits, table updated", result["meta"]["latest_data"])
