#!/usr/bin/env python3
"""Offline repository and Les Mills NZ timetable contracts."""
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


import cli
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    import io
    import json
    from contextlib import redirect_stdout, redirect_stderr
    from unittest.mock import patch
    import cli

    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())

    class Clock(cli.datetime):
        @classmethod
        def now(cls, tz):
            return cls(2026, 12, 27, tzinfo=tz)

    raw = json.dumps(empty).encode()
    cards = cli.BASE + "GetTimetableCards"
    for url, code in ((cards, 6), (cards + "?searchClassCodes=&searchTrainerNames=&searchClubCodes=10", 0)):
        replies = [(raw, "application/json", cli.CLUBS), (raw, "application/json", url)]
        with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), \
                redirect_stdout(io.StringIO()):
            assert cli.main(["Lambton Quay", "--json"]) == code
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli, "datetime", Clock), patch.object(cli, "fetch_json", return_value=empty), redirect_stdout(out), redirect_stderr(out):
            assert cli.main(["Lambton Quay", *flags]) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No classes listed" in out.getvalue()
    # The unfiltered eight-day timetable has classes either side of New Year's Day.
    calendar = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty-day.json").read_text())
    with patch.object(cli, "datetime", Clock), patch.object(cli, "fetch_json", return_value=calendar), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["Lambton Quay", "--date", "2027-01-01", "--json"]) == 0
    assert not json.loads(out.getvalue())["results"] and "No classes listed" in out.getvalue()
    truncated = dict(calendar, responseData=dict(calendar["responseData"],
                                                weekdays=calendar["responseData"]["weekdays"][:-1]))
    with patch.object(cli, "datetime", Clock), patch.object(cli, "fetch_json", return_value=truncated), \
            redirect_stdout(io.StringIO()):
        assert cli.main(["Lambton Quay", "--date", "2027-01-01", "--json"]) == 6
    for bad in (dict(empty, message="Unavailable"), dict(empty, nextPage=2),
                dict(empty, error="Unavailable"), dict(empty, errors=["Maintenance"]),
                dict(calendar, responseData=dict(calendar["responseData"], collapseTimes=[None])),
                dict(empty, responseData=dict(empty["responseData"], collapseTimes=[1])),
                dict(empty, responseData=dict(empty["responseData"], cards=None))):
        with patch.object(cli, "datetime", Clock), patch.object(cli, "fetch_json", side_effect=[empty, bad]), \
                redirect_stdout(io.StringIO()):
            assert cli.main(["Lambton Quay", "--date", "2027-01-01", "--json"]) == 6


def regressions():
    from unittest.mock import patch
    from smoke_test import run

    class Clock(cli.datetime):
        @classmethod
        def now(cls, tz):
            return cls(2026, 12, 27, tzinfo=tz)

    calendar = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty-day.json").read_text())
    data = calendar["responseData"]
    data["weekdays"].append({"date": "04 Jan 2027"})
    first = dict(data["cards"][0], className="BODYPUMP", startDate="04 Jan 2027",
                 startDateTime="04 Jan 2027 07:15", mainInstructorName="Example", secondaryInstructorName="Guest")
    data["cards"].extend([first, first, dict(first, mainInstructorName="Other", secondaryInstructorName="")])
    day = ["Lambton Quay", "--date", "2027-01-04"]
    with patch.object(cli, "datetime", Clock), patch.object(cli, "fetch_json", return_value=calendar) as fetch:
        code, result = run("Lambton Quay", "--date", "2027-01-01")
        assert code == 0 and not result["results"] and result["meta"]["latest_data"] == "2027-01-04"
        for term in ("body pump", "Bōdy–p’ump"):
            code, result = run(*day, "--search", term)
            assert code == 0
            a, b = result["results"]
            assert (a["main_instructor"], a["secondary_instructor"], a["source_cards"]) == ("Example", "Guest", 2)
            assert b["main_instructor"] == "Other" and b["secondary_instructor"] is None
        clubs = dict(calendar, responseData={"clubs": [*data["clubs"], {"clubName": "Bad Club"}]})
        data["cards"].append(dict(first, className="Bad Class", durationMins=0))
        fetch.side_effect = [clubs, calendar]
        code, result = run(*day)
        meta = result["meta"]
        assert not code and meta["skipped_count"] == 1 and meta["skipped"] == [6]
        assert "#6 (Bad Class)" in meta["warning"] and meta["skipped_clubs"] == ["#2 (Bad Club)"]
        fetch.side_effect = [clubs]
        assert run("Bad Club")[0] == 6
        fetch.side_effect = [calendar, dict(calendar, responseData=dict(data, error="Offline"))]
        assert run(*day)[0] == 6
        fetch.side_effect = None
        assert run("Lambton Quay", "--date", "2027-01-01")[0] == 6
        data["cards"].pop()
        # A whitespace-only room is unknown, just like an empty string.
        data["cards"].append(dict(first, startTime="08:15", startDateTime="04 Jan 2027 08:15",
                                  displayStartTime="8:15 AM", siteName="  "))
        code, result = run(*day)
        assert code == 0 and result["meta"]["skipped_count"] == 0
        assert result["results"][-1]["start"] == "08:15" and result["results"][-1]["room"] is None
        data["weekdays"].append({"date": "05 Jan 2027"})
        assert run("Lambton Quay", "--date", "2027-01-01")[0] == 6


if __name__ == "__main__":
    regressions()
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
