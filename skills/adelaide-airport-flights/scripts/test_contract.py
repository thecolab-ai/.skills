#!/usr/bin/env python3
"""Exercise board selection, local calendar, missing labels and malformed responses."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import ITEMS, SKILL, fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz):
        return cls(2026, 10, 4, 13, 45, tzinfo=timezone.utc).astimezone(tz)


def run(*args, items=ITEMS, failure=None, code=0, day="yesterday", board=("arrivals", "international")):
    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_json", return_value=items, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main([*board, "--day", day, *args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith("https://adelaideairport.com.au/") and data["meta"]["retrieved_at"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    data = run("--flight", "zz 007")
    meta = data["meta"]
    assert meta["latest_data"] == "2026-10-04" and meta["timezone_assumed"] == "Australia/Adelaide"
    assert meta["matched"] == 1 and meta["total"] == 2 and meta["paging_complete"]
    assert data["results"][0]["gate"] == "25A" and "direction=A&flightType=I" in meta["source_url"]
    for city in ("xxX", "Example City", "Exámple–City"):
        assert run("--city", city)["results"][0]["flight"] == "ZZ007"
    dep = dict(ITEMS[0], fromCode="ADL", toCode="YYY", toName="There", toName2="Stop", direction="D")
    assert run(items=[dep], board=("departures", "international"))["results"][0]["via"] == "Stop"
    run("--city", "Transit City", code=2)
    run("--flight", "ZZ7", code=2)
    run("--flight", " ", code=2)
    run(day="tonight", code=2)
    run(day="today", code=6)
    empty = run(items=ITEMS[:0])
    assert empty["results"] == [] and empty["meta"]["latest_data"] == "2026-10-04"
    assert "No flights listed" in empty["meta"]["note"]
    for bad in ({"next": 2}, [None], ITEMS * 2, [ITEMS[0], {}]):
        run(items=bad, code=6)
    for change in (dict(direction="D"), dict(toCode="SYD"), dict(flightType="D"), dict(airlineName=None),
                   dict(date="2027-01-01T00:00:00"), dict(scheduledDate="2026-10-05T00:00:00"),
                   dict(estimatedDate="2025-01-01T00:00:00"), dict(gateNumber=0), dict(flightNumber="7")):
        run(items=[ITEMS[0], dict(ITEMS[1], **change)], code=6)
    run(failure=cli.nzfetch.Blocked("403"), code=4)
    run(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = run(failure=cli.nzfetch.RateLimited("429", retry_after="20"), code=4)
    assert limited["error"]["retry_after"] == "20"


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(SKILL))
