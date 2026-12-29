#!/usr/bin/env python3
"""Offline timetable, freshness and query checks."""
from copy import deepcopy
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, fixture
from contract_test import audit_skill


def probe(expected, data, *args, failure=None, now=NOW):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli, "fetch_json", return_value=data, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = now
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
    midnight = datetime.fromisoformat("2026-12-24T00:02:00+11:00")
    assert "Older board" in probe(0, data, now=midnight)["meta"]["warning"]
    missing = deepcopy(data)
    missing["flight_set"]["flights"]["flight"][0].update(estimated_time=None, gate=None)
    assert probe(0, missing)["results"][0]["estimated"] is None
    found = probe(0, data, "arrivals", "--flight", "xx2", "--date", "2026-12-23")
    assert found["meta"]["total"] == 1 and found["results"][0]["flight"] == "ZZ1"
    assert found["results"][0]["carousel"] == "3"
    assert found["meta"]["partial"] and found["meta"]["time_window"] == data["flight_set"]["time_window"]
    assert found["results"][0]["remark"] == "Delayed"
    assert probe(0, data, "departures")["results"][0]["gate"] == "A"
    boarding = deepcopy(data)
    boarding["flight_set"]["flights"]["flight"][1]["scheduled_boarding_time"] = "24/12/2026 00:45:00"
    row = probe(0, boarding, "departures", "--flight", "“zz– 2”")["results"][0]
    assert row["scheduled_boarding_time"] == "2026-12-24T00:45:00"
    pending = deepcopy(boarding)
    pending["flight_set"]["flights"]["flight"][1]["scheduled_boarding_time"] = "TBC"
    row = probe(0, pending, "departures", "--flight", "ZZ2")["results"][0]
    assert row["scheduled_boarding_time"] is None and row["gate"] == "A"
    conflict = deepcopy(data)
    flights = conflict["flight_set"]["flights"]["flight"]
    flights.append(dict(flights[0], flight_number="zz-1", carousel="4"))
    assert probe(6, conflict, "arrivals", "--flight", "ZZ1")["meta"]["skipped_count"] == 2
    assert probe(0, conflict, "departures")["results"][0]["flight"] == "ZZ2"
    assert probe(0, data, "arrivals", "--flight", "xX 2")["results"][0]["scheduled_boarding_time"] is None
    probe(2, data, "arrivals", "--flight", "’ –")
    boarding["flight_set"]["flights"]["flight"][0]["leg"] = "X"
    with patch.object(cli, "fetch_json", return_value=boarding), patch.object(cli, "datetime", wraps=datetime) as clock, \
            redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
        clock.now.return_value = NOW
        assert cli.main(["departures"]) == 0
    assert "scheduled_boarding_time 2026-12-24T00:45:00" in out.getvalue()
    assert "Skipped 1" in err.getvalue() and "ZZ1" in err.getvalue()
    probe(2, data, "invalid")
    probe(2, data, "arrivals", "--flight", "ZZ99")
    probe(2, data, "arrivals", "--date", "2026-12-24")
    probe(6, dict(data, next="page2"))
    board = data["flight_set"]
    for change in (dict(airport="DRW"), dict(date="22/12/2026"), dict(flights={"flight": None}),
                   dict(time_window="23/12/2026 19:00:00 - 24/12/2026 20:00:00"),
                   dict(time_window="23/12/2026 21:06:00 - 23/12/2026 21:10:00"),
                   dict(version="2.0"), dict(flights=dict(board["flights"], next=2))):
        probe(6, {"flight_set": dict(board, **change)})
    for change in (dict(leg="X"), dict(codeshare_flights="NZ9"), dict(locations=[]), dict(scheduled_time=None), dict(primary_remark={})):
        bad = deepcopy(data)
        bad["flight_set"]["flights"]["flight"][0].update(change)
        assert probe(6, bad)["meta"]["skipped_count"] == 1
        good = probe(0, bad, "departures")
        assert good["results"][0]["flight"] == "ZZ2"
        assert good["meta"]["board_count"] == 2 and good["meta"]["skipped"][0]["flight"] == "ZZ1"
    mixed = deepcopy(data)
    entries = mixed["flight_set"]["flights"]["flight"]
    entries.extend([None, dict(entries[0], flight_number="ZZ3", airline=None)])
    partial = probe(0, mixed)
    assert partial["meta"]["skipped_count"] == 2 and partial["meta"]["skipped"][0]["position"] == 3
    probe(6, mixed, "arrivals", "--flight", "ZZ3")
    entries.append(dict(entries[0], carousel="4"))
    assert probe(0, mixed, "departures")["meta"]["skipped_count"] == 4
    probe(6, mixed)
    flights = board["flights"]["flight"]
    empty = {"flight_set": dict(board, flights={"flight": []})}
    result = probe(0, empty)
    assert result["results"] == [] and result["meta"]["latest_data"]
    assert "listed" in result["meta"]["warning"]
    with patch.object(cli, "run", return_value=result), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["arrivals"]) == 0
    assert "listed" in out.getvalue() and cli.URL in out.getvalue()
    probe(6, {"flight_set": dict(board, flights={}, error="unavailable")})
    del flights[1:]
    single = probe(0, data)
    assert single["results"] and "No departures listed" in single["meta"]["warning"]
    assert probe(0, data, "departures")["results"] == []
    flights.append(dict(flights[0], leg="D"))
    probe(0, data)
    flights[1] = flights[0]
    assert probe(0, data)["meta"]["skipped_count"] == 1
    flights[1] = dict(flights[0], leg="D")
    del flights[0]["airline"]
    probe(6, data)
    probe(4, data, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, data, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, failure=cli.nzfetch.FetchError("timeout"))
    return 0


def check_redirects():
    url = cli.URL
    body = json.dumps(fixture()).encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", url + "/")):
        assert cli.fetch_json(url) == json.loads(body)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", url + "?date=old")):
        try:
            cli.fetch_json(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Unexpected redirect accepted")


if __name__ == "__main__":
    check_redirects()
    raise SystemExit(main())
