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


def probe(expected, data, *args, failure=None, now=NOW, final=cli.URL):
    reply = (json.dumps(data).encode(), "application/json", final)
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=failure), \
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
    extra = deepcopy(data)
    arrival, departure = extra["flight_set"]["flights"]["flight"]
    arrival.update(flight_number="ZZ001", terminal="1", carousel="4", locations=["VIA", "BĀLI  EAST"])
    departure.update(scheduled_boarding_time="24/12/2026 00:45:00")
    row, = probe(0, extra, "arrivals", "--flight", "“zz–1”", "--location", "Bali-East")["results"]
    assert row["flight"] == "ZZ001" and row["terminal"] == "1" and row["carousel"] == "4"
    assert row["scheduled_boarding_time"] is None
    assert probe(0, extra, "arrivals", "--flight", "XX 02", "--location", "via")["results"] == [row]
    assert probe(0, extra, "departures")["results"][0]["scheduled_boarding_time"] == "2026-12-24T00:45:00+09:30"
    probe(2, extra, "arrivals", "--location", "missing")
    probe(2, extra, "arrivals", "--location", "’")
    probe(2, extra, "arrivals", "--flight", "Z1")
    reply = (json.dumps(extra).encode(), "application/json", cli.URL)
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = NOW
        assert cli.main(["arrivals"]) == cli.main(["departures"]) == 0
        assert "Terminal 1" in out.getvalue() and "Carousel 4" in out.getvalue()
        assert "Scheduled boarding 2026-12-24T00:45:00+09:30" in out.getvalue()
    assert cli.flight_key("8G 023") == cli.flight_key("8g23")
    extra["flight_set"]["flights"]["flight"].append(dict(arrival, flight_number="YY55", scheduled_time="bad"))
    meta = probe(0, extra)["meta"]
    assert meta["skipped_count"] == 1 and "3 (YY55)" in meta["warning"]
    probe(6, extra, "arrivals", "--location", "missing")
    # Optional data added to the board must not suppress a valid flight.
    for field, bad in (("carousel", 4), ("terminal", {}), ("scheduled_boarding_time", "TBC")):
        changed = deepcopy(data)
        changed["flight_set"]["flights"]["flight"][1][field] = bad
        result = probe(0, changed, "departures", "--flight", "ZZ2")
        row, = result["results"]
        assert row["gate"] == "A" and row[field] is None
        warning = result["meta"]["warning"]
        assert field in warning and "ZZ2" in warning and not result["meta"]["skipped_count"]
    empty = deepcopy(data)
    empty["flight_set"]["flights"]["flight"] = []
    result = probe(0, empty)
    assert result["results"] == [] and result["meta"]["latest_data"]
    assert "listed" in result["meta"]["warning"]
    with patch.object(cli, "run", return_value=result), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["arrivals"]) == 0
    assert "listed" in out.getvalue() and cli.URL in out.getvalue()
    probe(6, data, final=cli.URL + "/other")
    probe(0, data, final=cli.URL + "/")
    for empty in (None, ""):
        changed = deepcopy(data)
        changed["flight_set"]["flights"]["flight"][0].update(
            gate=empty, primary_remark=empty, estimated_time=empty)
        row = probe(0, changed)["results"][0]
        assert row["estimated"] is row["gate"] is row["public_status"] is None
        assert probe(0, changed, "departures")["results"][0]["gate"] == "A"
    missing = deepcopy(data)
    flight = missing["flight_set"]["flights"]["flight"][0]
    flight["codeshare_flights"] = None
    assert probe(0, missing)["results"][0]["codeshares"] is None
    assert "ZZ1" in probe(0, missing, "departures")["meta"]["warning"]
    del flight["codeshare_flights"]
    assert "incomplete" in probe(6, missing, "arrivals", "--flight", "XX2")["error"]["message"]
    missing["flight_set"]["flights"]["flight"].insert(0, dict(flight, scheduled_time="bad"))
    assert probe(0, missing)["meta"]["skipped_rows"] == [1]
    found = probe(0, data, "arrivals", "--flight", "xx2", "--date", "2026-12-23")
    assert found["meta"]["total"] == 1 and found["results"][0]["flight"] == "ZZ1"
    assert found["results"][0]["public_status"] == "Delayed"
    assert probe(0, data, "departures")["results"][0]["gate"] == "A"
    assert probe(0, data, now=NOW.replace(day=26))["results"][0]["flight"] == "ZZ1"
    probe(2, data, "invalid")
    probe(2, data, "arrivals", "--flight", "ZZ99")
    other = deepcopy(data)
    other["flight_set"]["flights"]["flight"][0]["codeshare_flights"] = None
    probe(2, other, "departures", "--flight", "ZZ99")
    probe(2, data, "arrivals", "--date", "2026-12-24")
    probe(6, dict(data, next="page2"))
    old = dict(data["flight_set"], time_window="23/12/2026 16:00:00 - 25/12/2026 18:00:00")
    assert "Stale flight window" in probe(0, dict(flight_set=old))["meta"]["warning"]
    for change in (dict(airport="ASP"), dict(date="22/12/2026"), dict(flights={"flight": None}),
                   dict(time_window="23/12/2026 19:00:00 - 25/12/2026 21:00:00")):
        probe(6, dict(flight_set=dict(data["flight_set"], **change)))
    for change in (dict(leg="X"), dict(locations=[]), dict(scheduled_time=None), dict(primary_remark={})):
        bad = deepcopy(data)
        bad["flight_set"]["flights"]["flight"][0].update(change)
        probe(6, bad, "arrivals")
    flights = data["flight_set"]["flights"]["flight"]
    del flights[1:]
    assert "No departures listed" in probe(0, data)["meta"]["warning"]
    assert probe(0, data, "departures")["results"] == []
    flights.append(flights[0])
    probe(6, data, "departures")
    del flights[0]["airline"]
    probe(6, data)
    probe(4, data, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, data, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
