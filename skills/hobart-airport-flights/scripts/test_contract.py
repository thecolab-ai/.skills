#!/usr/bin/env python3
"""Offline timetable, freshness and query checks."""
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
    found = probe(0, data, "arrivals", "--flight", "xx1", "--date", "2026-12-24")
    assert found["meta"]["total"] == 1 and found["results"][0]["flight"] == "ZZ1"
    assert found["results"][0]["public_status"] is None
    assert probe(0, data, "departures")["results"][0]["public_status"] == "Cancelled"
    probe(2, data, "invalid")
    probe(2, data, "arrivals", "--flight", "ZZ99")
    probe(2, data, "arrivals", "--date", "2026-12-23")
    first = data["arrivals"][0]
    coastal = dict(first, **{"from": "Gold Coast"})
    mixed = dict(data, arrivals=[dict(first, flight_number="ZZ3", status={}), coastal, None])
    found = probe(0, mixed, "arrivals", "--flight", "“xx 1”", "--port", "Gōld–Coast")
    assert found["results"][0]["airline_code"] == "ZZ"
    assert found["meta"]["skipped_count"] == 2 and "ZZ3" in found["meta"]["warning"]
    assert "arrivals row 3" in found["meta"]["skipped"][1]
    assert probe(6, mixed, "arrivals", "--flight", "ZZ3")["meta"]["skipped_count"] == 2
    assert probe(0, mixed, "departures", "--status", "cancelled")["results"]
    probe(2, mixed, "departures", "--status", "Boarding")
    probe(2, data, "arrivals", "--port", "Other")
    probe(2, data, "arrivals", "--flight", "ZZ")
    probe(0, data, "arrivals", "--flight", "zz–1")
    for key in ("--flight", "--port", "--status"):
        probe(2, data, "arrivals", key, " ’ ")
    bad = dict(data, departures=[dict(data["departures"][0], scheduled_time=None)])
    assert probe(0, bad)["meta"]["skipped_count"] == 1
    stale = dict(data, arrivals=[dict(first, scheduled_time="2026-12-22T11:10:00+11:00")])
    assert "historical" in probe(0, stale)["meta"]["warning"]
    raw = json.dumps(dict(data, arrivals=[first, coastal])).replace('"gate":', '"gate": "2", "gate":', 1)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw.encode(), "application/json", cli.URL)):
        assert cli.run(["arrivals"])["meta"]["skipped_count"] == 1
    nested = json.dumps(data).replace('"status": ""', '"status": {"x":1,"x":2}', 1)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(nested.encode(), "application/json", cli.URL)):
        assert cli.run(["arrivals"])["error"]["code"] == 6
    repeated = dict(data, arrivals=[first, dict(first, gate="", codeshare_flights=[])])
    found = probe(0, repeated, "arrivals", "--flight", "ZZ1")
    assert found["meta"]["total"] == 2 and "repeat" in found["meta"]["warning"]
    assert [r["gate"] for r in found["results"]] == ["8", None]
    assert all(r["same_flight_time_rows"] == 2 for r in found["results"])
    code = probe(0, repeated, "arrivals", "--flight", "XX1")
    assert code["meta"]["total"] == 1 and code["results"][0]["same_flight_time_rows"] == 2
    twin = dict(first, flight_number="ZZ–1", gate="", status="Cancelled",
                estimated_time="2026-12-24T11:50:00+11:00")
    board = dict(data, arrivals=[first, twin])
    result = probe(0, board, "arrivals", "--flight", "ZZ1", "--status", "Cancelled")
    row, = result["results"]
    assert row["same_flight_time_rows"] == 2
    assert set(row["differing_fields"]) == {"gate", "public_status", "estimated"}
    assert "public_status" in result["meta"]["warning"]
    invalid_code = probe(0, dict(data, arrivals=[dict(first, airline_code={})]))
    assert invalid_code["results"][0]["airline_code"] is None
    assert "airline code" in invalid_code["meta"]["warning"]
    dep = probe(0, repeated, "departures")
    assert dep["results"][0]["same_flight_time_rows"] == 1 and "repeat" not in dep["meta"]["warning"]
    exact = probe(0, dict(data, arrivals=[first, first]))
    assert len(exact["results"]) == 2 and exact["results"][0]["same_flight_time_rows"] == 2
    for bad in (dict(arrivals={}), dict(next="page2"), dict(departures=None),
                dict(last_refresh="2026-12-23T23:00:00+11:00")):
        probe(6, dict(data, **bad))
    for change in (dict(status={}), {"from": None}, dict(scheduled_time=None),
                   dict(scheduled_time="2026-12-23T18:15:00+10:00")):
        probe(6, dict(data, arrivals=[dict(first, **change)]))
    incomplete = {k: v for k, v in first.items() if k not in ("gate", "carousel", "status", "estimated_time")}
    row = probe(0, dict(data, arrivals=[incomplete]))["results"][0]
    assert all(row[k] is None for k in ("gate", "baggage", "public_status", "estimated"))
    old = probe(0, data, now=NOW.replace(day=25))
    assert "Stale" in old["meta"]["warning"] and "historical" in old["meta"]["warning"]
    probe(4, data, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, data, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, failure=cli.nzfetch.FetchError("timeout"))
    return 0


def check_empty():
    data = fixture()
    empty = dict(data, arrivals=[], departures=[])
    result = probe(0, empty)
    assert result["results"] == [] and result["meta"]["latest_data"]
    assert "listed" in result["meta"]["warning"]
    with patch.object(cli, "run", return_value=result), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["arrivals"]) == 0
    assert "listed" in out.getvalue() and cli.URL in out.getvalue()
    conflict = b'{"arrivals": [],' + json.dumps(data).encode()[1:]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(conflict, "application/json", cli.URL)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["arrivals", "--json"]) == 6
    assert json.loads(out.getvalue())["error"]["code"] == 6
    assert probe(0, dict(data, arrivals=[]))["results"] == []
    probe(6, data, final=cli.URL.split("/wp-json")[0] + "/")
    probe(0, data, final=cli.URL.rstrip("/"))
    mixed = probe(0, dict(fixture(), arrivals=[]), "departures")
    assert mixed["results"] and "Arrivals" in mixed["meta"]["warning"]


if __name__ == "__main__":
    check_empty()
    raise SystemExit(main())
