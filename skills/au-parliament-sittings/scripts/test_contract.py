"""Offline checks for year discovery and all-day iCalendar events."""
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
YEAR = cli.datetime.now(cli.ZoneInfo(cli.ZONE)).year
PAGE = f'<html><a href="https://static.aph.gov.au/test.ics?x=1&amp;y=2">{YEAR} Sitting Calendar</a></html>'
FILE = (SKILL / "tests/fixtures/events.ics").read_text().replace("2021", str(YEAR))


def check(*args, page=PAGE, body=FILE):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page, body]):
        return cli.run([*args, "--json"])


def fixtures():
    old = check(page=PAGE.replace(str(YEAR), "2021"), body=FILE.replace(str(YEAR), "2021"))
    assert "Stale" in old["meta"]["warning"] and len(old["results"]) == 2
    data = check()
    first, second = data["results"]
    assert data["meta"]["source_url"].endswith("?x=1&y=2") and not data["meta"]["partial"]
    assert first["end_inclusive"] == f"{YEAR}-02-04" and first["location"] == "Example, ACT"
    assert first["description"] == "Sample text with folding" and second["description"] is None
    assert check("--date", f"{YEAR}-02-03")["meta"]["matches"] == 2
    assert check("--date", f"{YEAR}-02-05")["results"] == []
    assert check("--search", "TEXT")["results"] == [first]
    assert check("--search", "absent")["meta"]["matches"] == 0
    for value in (FILE.replace("event-two", "event-one"), FILE.replace("0204", "0201"),
                  FILE.replace("SUMMARY:Example cut-off", "STATUS:CANCELLED")):
        x = check(body=value)
        assert x["results"] == [first] and x["meta"]["partial"] and x["meta"]["skipped_count"] == 1


def truncated_fields():
    # Keep one other readable sitting when the damaged event is skipped.
    sample = FILE.replace("Example cut-off", "Second sitting")
    for before, after in (("0202", "022"), ("0205", "025"), ("T000000Z", "T00000Z")):
        data = check("--date", f"{YEAR}-02-02", body=sample.replace(before, after, 1))
        assert not data["results"] and data["meta"]["partial"]
        assert data["meta"]["skipped"][0]["uid"] == "event-one"
    november = sample.replace("0202", "110").replace("0205", "1112")
    data = check("--date", f"{YEAR}-04-15", body=november)
    assert not data["results"] and data["meta"]["skipped_count"] == 1


def hostile():
    for value in ("", FILE[:-3], FILE.replace("DTSTART", "DATE"), FILE.replace("END:VEVENT", "")):
        assert check(body=value)["error"]["code"] == 6
    for value in ("", PAGE.replace(str(YEAR), "1999"), PAGE.replace("static.aph.gov.au", "example.org")):
        assert check(page=value)["error"]["code"] == 6
    for args in (["--date", "1999-01-01"], ["--date", "2026-04-31"], ["--search", " "], ["--unknown"]):
        assert check(*args)["error"]["code"] == 2
    assert check(page=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert check(body=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = check(body=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "15"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    fixtures()
    truncated_fields()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
