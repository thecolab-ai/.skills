#!/usr/bin/env python3
"""Offline timetable, freshness and query checks."""
from copy import deepcopy
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, fixture
from contract_test import audit_skill


def probe(expected, data, *args, failure=None):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_json", return_value=data, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = NOW
        code = cli.main([*(args or ("arrivals",)), "--json"])
    result = json.loads(out.getvalue())
    assert code == expected, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    data = fixture()
    found = probe(0, data, "arrivals", "--flight", "xx2", "--date", "2026-12-23")
    assert found["meta"]["total"] == 1 and found["results"][0]["flight"] == "ZZ1"
    assert found["results"][0]["public_status"] == "Delayed"
    assert probe(0, data, "departures")["results"][0]["gate"] == "A"
    probe(2, data, "invalid")
    probe(2, data, "arrivals", "--flight", "ZZ99")
    probe(2, data, "arrivals", "--date", "2026-12-24")
    probe(6, dict(data, next="page2"))
    for change in (dict(airport="ASP"), dict(date="22/12/2026"), dict(flights={"flight": []}),
                   dict(time_window="23/12/2026 16:00:00 - 25/12/2026 18:00:00"),
                   dict(time_window="23/12/2026 19:00:00 - 25/12/2026 21:00:00")):
        probe(6, dict(flight_set=dict(data["flight_set"], **change)))
    for change in (dict(leg="X"), dict(locations=[]), dict(scheduled_time=None), dict(primary_remark={})):
        bad = deepcopy(data)
        bad["flight_set"]["flights"]["flight"][0].update(change)
        probe(6, bad)
    flights = data["flight_set"]["flights"]["flight"]
    del flights[1:]
    probe(6, data)
    flights.append(flights[0])
    probe(6, data)
    del flights[0]["airline"]
    probe(6, data)
    probe(4, data, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, data, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
