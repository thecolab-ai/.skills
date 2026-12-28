"""Offline publication checks and all-day iCalendar edge cases."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
ROOT = SKILL / "tests/fixtures"
PAGE = (ROOT / "index.html").read_text()
ICS = (ROOT / "sample.ics").read_text()


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 24, tzinfo=tz)


def check(page=PAGE, raw=ICS, args=()):
    with patch.object(cli, "datetime", Clock), patch.object(cli.time, "sleep") as delay, \
            patch.object(cli, "fetch_text", side_effect=[page, raw]):
        data = cli.run([*args, "--json"])
        if data["results"]:
            delay.assert_called_once_with(20)
        return data


def fixtures():
    for link in ('<a href="?page=2">2</a>', '<link rel="alternate next" href="/more">'):
        assert check(PAGE.replace("</html>", link + "</html>"))["error"]["code"] == 6
    data = check()
    a, b = data["results"]
    assert data["meta"]["total"] == 2 and not data["meta"]["partial"]
    assert a["start"] == a["end"] == "2027-06-10" and a["sitting_week"] is None
    assert b["start"] == "2027-11-30" and b["end"] == "2027-12-01" and b["sitting_week"] == 1
    for month in ("11", "12"):
        assert check(args=["--month", month])["results"] == [b]
    for args in (["--unknown"], ["--month", "13"], ["--month", "4"]):
        assert check(args=args)["error"]["code"] == 2
    for old, new in (("20270610", "2027610"), ("20270611", "20270610"), ("20270611", "20271311"),
                     ("UID:first", "STATUS:CANCELLED\nUID:first"), ("UID:first", "RRULE:FREQ=DAILY\nUID:first"),
                     ("20261221T012345Z", "20261221T016145Z"), ("DESCRIPTION", "UNKNOWN")):
        bad = ICS.replace(old, new, 1)
        data = check(raw=bad)
        assert data["results"] == [b] and data["meta"]["skipped"][0]["event"] == 1
        assert check(raw=bad, args=["--month", "6"])["error"]["code"] == 6
    for raw in (ICS[:-20], ICS.replace("UID:second", "UID:first"), "", ICS.replace("BEGIN:VEVENT", "", 1)):
        assert check(raw=raw)["error"]["code"] == 6
    for old, new in (("2026", "2099"), ("www.parliament.", "other."), ("<a href", "<a hidden href"),
                     ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>')):
        assert check(PAGE.replace(old, new))["error"]["code"] == 6
    assert check(PAGE.replace("week 1", "week 2"))["meta"]["warnings"]
    _, _, warnings = cli.parse(ICS, 2027, {"1"}, datetime(2028, 1, 1, tzinfo=cli.timezone.utc))
    assert "Past calendar" in warnings[0]
    assert check(cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert check(raw=cli.nzfetch.FetchError("404"))["error"]["code"] == 5
    error = check(raw=cli.nzfetch.RateLimited("429", retry_after="20"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "20"


def check_empty_listing():
    empty = ICS.split("BEGIN:VEVENT")[0] + "END:VCALENDAR"
    assert check(raw=empty)["error"]["code"] == 6
    assert check(PAGE.split("<li>")[0] + "</ul></html>", empty)["error"]["code"] == 6


def check_event_revisions():
    # A cancelled revision can share the original's UID.
    original = ICS.split("BEGIN:VEVENT", 1)[1].split("END:VEVENT", 1)[0]
    revision = "BEGIN:VEVENT" + original + "STATUS:CANCELLED\nEND:VEVENT\n"
    raw = ICS.replace("END:VCALENDAR", revision + "END:VCALENDAR")
    result = check(raw=raw)
    assert result["results"] == check()["results"][1:]
    assert result["meta"]["skipped_count"] == 2
    assert check(raw=raw, args=["--month", "6"])["error"]["code"] == 6
    for fold in ("\r\n ", "\n\t"):
        folded = ICS.replace("Sample day", "Sam" + fold + "ple day")
        assert check(raw=folded)["results"] == check()["results"]


def check_redirects():
    from unittest import TestCase

    url = cli.URL
    canonical = url + "/"
    invalid = (url + "/other", url + "?page=2")
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", canonical)
        assert cli.fetch_text(url, 700_000) == "page"
        for final in invalid:
            fetch.return_value = (b"page", "text/html", final)
            with TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_text(url, 700_000)


if __name__ == "__main__":
    check_event_revisions()
    check_redirects()
    check_empty_listing()
    fixtures()
    raise SystemExit(run_contract_test(SKILL))
