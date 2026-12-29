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


def probe(expected, data, *args, failure=None, final=cli.URL):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure,
                         return_value=(json.dumps(data).encode(), "application/json", final)), \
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
    for query in ("xx 2", "‘xX–2’", " ZZ-1 ", "Zzʼ1"):
        assert probe(0, data, "arrivals", "--flight", query)["results"] == found["results"]
    probe(2, data, "arrivals", "--flight", "–")
    probe(6, data, final=cli.URL + "/maintenance")
    extra = deepcopy(data)
    listings = extra["flight_set"]["flights"]["flight"]
    listings[0].update(aircraft_type="E90", carousel="2", terminal="1")
    listings[:0] = [dict(listings[0], locations=[]), None, dict(listings[0], flight_number="ZZ3", leg="X")]
    partial = probe(0, extra)
    assert partial["meta"]["skipped_count"] == 3
    assert partial["meta"]["skipped"] == ["row 1 ZZ1", "row 2", "row 3 ZZ3"]
    assert "ZZ3" in partial["meta"]["warning"]
    row, = partial["results"]
    assert (row["terminal"], row["carousel"], row["aircraft_type"]) == ("1", "2", "E90")
    assert probe(0, extra, "departures")["results"][0]["carousel"] is None
    unusual = deepcopy(data)
    unusual["flight_set"]["flights"]["flight"][0].update(terminal=1, carousel=2, aircraft_type={})
    kept = probe(0, unusual, "arrivals", "--flight", "XX2")
    row, = kept["results"]
    assert row["flight"] == "ZZ1" and row["terminal"] == "1" and row["carousel"] == "2"
    assert row["aircraft_type"] is None and "aircraft_type" in kept["meta"]["warning"]
    assert "skipped_count" not in kept["meta"]
    probe(2, unusual, "arrivals", "--flight", "ZZ99")
    probe(6, extra, "arrivals", "--flight", "ZZ3")
    probe(2, data, "invalid")
    probe(2, data, "arrivals", "--flight", "ZZ99")
    probe(2, data, "arrivals", "--date", "2026-12-24")
    probe(6, dict(data, next="page2"))
    old = dict(data["flight_set"], time_window="23/12/2026 16:00:00 - 25/12/2026 18:00:00")
    assert "Stale" in probe(0, dict(flight_set=old))["meta"]["warning"]
    for change in (dict(airport="DRW"), dict(date="22/12/2026"), dict(flights={"flight": None}),
                   dict(time_window="23/12/2026 19:00:00 - 25/12/2026 21:00:00")):
        probe(6, dict(flight_set=dict(data["flight_set"], **change)))
    for change in (dict(leg="X"), dict(codeshare_flights="NZ9"), dict(locations=[]), dict(scheduled_time=None), dict(primary_remark={})):
        bad = deepcopy(data)
        bad["flight_set"]["flights"]["flight"][0].update(change)
        probe(6, bad)
    blank = deepcopy(data)
    blank["flight_set"]["flights"]["flight"][0]["estimated_time"] = " "
    assert probe(0, blank, "arrivals")["results"][0]["estimated"] is None
    blank["flight_set"]["flights"]["flight"][0].update(estimated_time=None, terminal=None, gate=None)
    row, = probe(0, blank)["results"]
    assert row["estimated"] is None and row["terminal"] is None and row["gate"] is None
    blank["flight_set"]["flights"]["flight"][0]["estimated_time"] = "bad estimate"
    probe(6, blank)
    flights = data["flight_set"]["flights"]["flight"]
    del flights[1:]
    assert "No departures listed" in probe(0, data, "arrivals")["meta"]["warning"]
    assert probe(0, data, "departures")["results"] == []
    flights.append(flights[0])
    duplicate = probe(0, data)
    assert len(duplicate["results"]) == 1 and duplicate["meta"]["skipped"] == ["row 2 ZZ1"]
    del flights[0]["airline"]
    probe(6, data)
    probe(4, data, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, data, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, failure=cli.nzfetch.FetchError("timeout"))
    return 0


def check_empty_listing():
    empty = fixture()
    empty["flight_set"]["flights"]["flight"].clear()

    result = probe(0, empty, "departures")
    assert result["results"] == [] and "No departures listed" in result["meta"]["warning"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(json.dumps(empty).encode(), "application/json", cli.URL)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["arrivals"]) == 0
    assert "No arrivals listed" in out.getvalue() and cli.URL in out.getvalue()
    probe(6, dict(empty, error="maintenance"), "departures")
    empty["flight_set"]["flights"]["total"] = 1
    probe(6, empty, "departures")


if __name__ == "__main__":
    check_empty_listing()
    raise SystemExit(main())
