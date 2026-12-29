"""Offline checks for year discovery and all-day iCalendar events."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
YEAR = cli.datetime.now(cli.ZoneInfo(cli.ZONE)).year
PAGE = f'<html><a href="https://static.aph.gov.au/test.ics?x=1&amp;y=2">{YEAR} Sitting Calendar</a></html>'
FILE = (SKILL / "tests/fixtures/events.ics").read_text().replace("2021", str(YEAR))


def check(*args, page=PAGE, body=FILE):
    with patch.object(cli, "fetch_text", side_effect=[page, body]):
        return cli.run([*args, "--json"])


def fixtures():
    import re
    body = re.sub("BEGIN:VEVENT.*?END:VEVENT", "", FILE, flags=re.S)
    for flags in (["--json"], []):
        with patch.object(cli, "fetch_text", side_effect=[PAGE, body]), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main([] + flags) == 0, out.getvalue()
        assert "No events listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    empty = check(body=body)
    assert empty["results"] == [] and "No events listed" in empty["meta"]["warning"]
    assert check(body=body.replace("VERSION:2.0", "VERSION:1.0"))["error"]["code"] == 6
    assert check(body=body.replace("VERSION:2.0", "VERSION:2.0\nVERSION:1.0"))["error"]["code"] == 6
    old = check(page=PAGE.replace(str(YEAR), "2021"), body=FILE.replace(str(YEAR), "2021"))
    assert "Stale" in old["meta"]["warning"] and len(old["results"]) == 2
    data = check()
    first, second = data["results"]
    assert data["meta"]["source_url"].endswith("?x=1&y=2") and not data["meta"]["partial"]
    assert first["end_inclusive"] == f"{YEAR}-02-04" and first["location"] == "Example, ACT"
    assert first["description"] == "Sample text with folding" and second["description"] is None
    assert check("--date", f"{YEAR}-02-03")["meta"]["matches"] == 2
    empty = check("--date", f"{YEAR}-02-05")
    assert "error" not in empty and not empty["results"] and empty["meta"]["total_events"] == 2
    for field in ("status:CANCELLED", "RDATE;VALUE=DATE:20210211"):
        changed = check(body=FILE.replace("UID:event-two", field + "\nUID:event-two"))
        assert changed["meta"]["partial"] and changed["results"] == [first]
    assert check("--search", "TEXT")["results"] == [first]
    assert check("--search", "absent")["meta"]["matches"] == 0
    for value in (FILE.replace("event-two", "event-one"), FILE.replace("0204", "0201"),
                  FILE.replace("SUMMARY:Example cut-off", "STATUS:CANCELLED")):
        x = check(body=value)
        assert x["results"] == [first] and x["meta"]["partial"] and x["meta"]["skipped_count"] == 1


def truncated_fields():
    damaged = check(body=FILE.replace("0202", "0231"))
    assert [r["uid"] for r in damaged["results"]] == ["event-two"]
    assert damaged["meta"]["skipped_count"] == 1 and damaged["meta"]["skipped"][0]["uid"] == "event-one"
    # Keep one other readable sitting when the damaged event is skipped.
    sample = FILE.replace("Example cut-off", "Second sitting")
    for before, after in (("0202", "022"), ("0205", "025"), ("T000000Z", "T00000Z")):
        data = check("--date", f"{YEAR}-02-02", body=sample.replace(before, after, 1))
        assert data["error"]["code"] == 6 and data["meta"]["partial"]
        assert data["meta"]["skipped"][0]["uid"] == "event-one"
    november = sample.replace("0202", "110").replace("0205", "1112")
    data = check("--date", f"{YEAR}-04-15", body=november)
    assert data["error"]["code"] == 6 and data["meta"]["skipped_count"] == 1


def chambers():
    for title, matches in (("Parliament Sitting – Both Houses (Budget)", {"house", "senate", "both"}),
                           ("House Sitting Only, Budget Estimates", {"house"}),
                           ("Senate Sitting Only", {"senate"})):
        sample = FILE.replace("Example sitting", title).replace("Example cut-off", "Senate 2/3 cut-off")
        for chamber in ("house", "senate", "both"):
            result = check("--chamber", chamber.upper(), "--date", f"{YEAR}-02-03", body=sample)
            assert "error" not in result, result
            assert [r["uid"] for r in result["results"]] == (["event-one"] if chamber in matches else [])
            if result["results"]:
                assert result["results"][0]["sitting_chamber"] == ("both" if "both" in matches else chamber)
        assert check("--chamber", "senate", "--search", "cut–off", body=sample)["results"] == []
    assert check("--chamber", "senate")["error"]["code"] == 6  # Unknown sitting label
    for unknown in ("House Sitting Only (cancelled)", "New event"):
        changed = sample.replace("Senate 2/3 cut-off", unknown + "\nDESCRIPTION:House sitting days")
        partial = check("--chamber", "senate", body=changed)
        assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["matches"] == 1
        assert check("--chamber", "house", body=changed)["error"]["code"] == 6
    assert check("--chamber", "invalid")["error"]["code"] == 2
    accented = sample.replace("Senate Sitting Only", "Sēnate Sītting Only")
    assert check("--chamber", "Sēnate", body=accented)["meta"]["matches"] == 1
    cancelled = sample.replace("VERSION:2.0", "VERSION:2.0\nMETHOD:CANCEL")
    assert check("--chamber", "senate", body=cancelled)["error"]["code"] == 6
    assert check(page="<!--" + PAGE + "--></html>")["error"]["code"] == 6


def redirects():
    landing = ("https://www.aph.gov.au/News_and_Events/Events_Calendar/Events_Search_Result"
               "#range=yearly&display=calendar&from=2026-01-01&to=2026-12-31")
    source = "https://static.aph.gov.au/test.ics"
    for index, file, valid in ((landing, source + "?y=2&x=1", True),
                               (cli.INDEX + "/", source + "?x=1&y=2", True),
                               (landing, source, False),
                               (landing, source + "?x=1&y=3", False),
                               (landing, source + "?x=1", False),
                               (landing, source.replace("test.", "other.") + "?x=1&y=2", False),
                               (cli.INDEX + "/other", source + "?x=1&y=2", False)):
        pages = [(PAGE.encode(), "text/html", index), (FILE.encode(), "text/calendar", file)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=pages):
            data = cli.run(["--search", "absent", "--json"])
        assert data["results"] == []
        if valid:
            assert "error" not in data and data["meta"]["total_events"] == 2
        else:
            assert data["error"]["code"] == 6 and "redirect" in data["error"]["message"]


def hostile():
    for value in ("", FILE[:-3], FILE.replace("DTSTART", "DATE"), FILE.replace("END:VEVENT", ""),
                  FILE.replace("BEGIN:VEVENT", "").replace("END:VEVENT", "")):
        assert check(body=value)["error"]["code"] == 6
    paged = PAGE.replace('</html>', '<a href="?page=2">Next</a></html>')
    assert check(page=paged)["error"]["code"] == 6
    assert check(page=paged.replace("?page=2", "/calendar?year=2027&amp;page=2"))["error"]["code"] == 6
    # A missing event wrapper must not turn a damaged calendar into a verified miss.
    orphan = FILE.replace("BEGIN:VEVENT", "", 1).replace("END:VEVENT", "", 1).replace("cut-off", "sitting")
    assert check("--search", "absent", body=orphan)["error"]["code"] == 6
    for value in ("", PAGE + '<link rel = "alternate next">', PAGE.replace(str(YEAR), "1999"),
                  PAGE.replace("static.aph.gov.au", "example.org")):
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
    redirects()
    fixtures()
    truncated_fields()
    chambers()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
