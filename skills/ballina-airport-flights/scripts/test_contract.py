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
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(json.dumps(data).encode(), "application/json", final),
                         side_effect=failure), \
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
    missing["data"][0].update(estimated_time=None, gate=None)
    assert probe(0, missing)["results"][0]["estimated"] is None
    found = probe(0, data, "arrivals", "--flight", "xx2", "--date", "2026-12-23")
    assert found["meta"]["total"] == 1 and found["results"][0]["flight"] == "ZZ1"
    assert found["results"][0]["remark"] == "Delayed"
    assert probe(0, data, "departures")["results"][0]["gate"] == "A"
    timed = deepcopy(data)
    timed["data"][1].update(actual_time="24/12/2026 01:07:00", actual_boarding_time="24/12/2026 00:45:00",
                            scheduled_boarding_time="24/12/2026 00:40:00")
    dep = probe(0, timed, "departures", "--flight", "“zz–2”")["results"][0]
    assert dep["actual"] == "2026-12-24T01:07:00"
    assert dep["actual_boarding"].endswith("00:45:00") and dep["scheduled_boarding"].endswith("00:40:00")
    damaged = deepcopy(timed)
    damaged["data"][1].update(actual_boarding_time="TBC", actual_time={})
    kept = probe(0, damaged, "departures", "--flight", "ZZ2")
    flight, = kept["results"]
    assert flight["actual"] is None and flight["actual_boarding"] is None
    assert flight["invalid_times"] == ["actual", "actual_boarding"]
    assert flight["scheduled"] == dep["scheduled"] and flight["scheduled_boarding"] == dep["scheduled_boarding"]
    assert "actual_boarding" in kept["meta"]["warning"] and "ZZ2" in kept["meta"]["warning"]
    with patch.object(cli, "run", return_value=probe(0, timed, "departures")), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["departures"]) == 0
    assert dep["actual"] in out.getvalue() and dep["actual_boarding"] in out.getvalue()
    assert probe(0, data, "arrivals", "--flight", "xX 2")["results"][0]["actual"] is None
    assert cli.flight_key("JĀ–12") == cli.flight_key("ja12")
    assert "Supply" in probe(2, data, "arrivals", "--flight", " ’ ")["error"]["message"]
    probe(2, data, "invalid")
    probe(2, data, "arrivals", "--flight", "ZZ99")
    probe(2, data, "arrivals", "--date", "2026-12-24")
    probe(6, dict(data, next="page2"))
    for change in (dict(airport="DRW"), dict(date="25/12/2026"), dict(data=[], count=1),
                   dict(count=3), dict(is_fallback=True), dict(success=False)):
        probe(6, dict(data, **change))
    for change in (dict(leg="X"), dict(codeshare_flights="NZ9"), dict(locations=[]), dict(scheduled_time=None), dict(primary_remark={})):
        bad = deepcopy(data)
        bad["data"][0].update(change)
        assert "Skipped 1" in probe(6, bad)["error"]["message"]
        good = probe(0, bad, "departures")
        assert good["results"][0]["flight"] == "ZZ2"
        assert good["meta"]["skipped"] == ["Row 1 (ZZ1)"] and good["meta"]["skipped_count"] == 1
        assert good["meta"]["board_count"] == 2 and "ZZ1" in good["meta"]["warning"]
    mixed = dict(data, count=4, data=data["data"] + [None, dict(data["data"][0], gate="B")])
    result = probe(0, mixed, "departures")
    assert result["meta"]["skipped_count"] == 3 and result["meta"]["total"] == 1
    assert "duplicate" in result["meta"]["warning"]
    probe(6, mixed, "arrivals")
    for change in (dict(flight_number="zz–1"), dict(locations=[])):
        duplicate = dict(data, count=3, data=data["data"] + [dict(data["data"][0], **change)])
        probe(6, duplicate, "arrivals", "--flight", "ZZ1")
        assert probe(0, duplicate, "departures")["meta"]["skipped_count"] == 2
    flights = data["data"]
    del flights[1:]
    probe(6, data)
    flights.append(dict(flights[0], leg="D"))
    probe(0, data)
    flights[1] = flights[0]
    probe(6, data)
    del flights[0]["airline"]
    probe(6, data)
    probe(4, data, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, data, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, failure=cli.nzfetch.FetchError("timeout"))
    return 0


def check_empty():
    feed = fixture()
    feed.update(count=0, data=feed["data"][:0])
    probe(6, dict(feed, count=False))
    probe(6, dict(feed, data={}))
    empty = feed
    result = probe(0, empty)
    assert result["results"] == [] and result["meta"]["latest_data"]
    assert "listed" in result["meta"]["warning"]
    with patch.object(cli, "run", return_value=result), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["arrivals"]) == 0
    assert "listed" in out.getvalue() and cli.URL in out.getvalue()
    probe(6, fixture(), final=cli.URL + "?leg=D")
    probe(0, fixture(), final=cli.URL + "/")
    one = dict(fixture(), count=1, data=fixture()["data"][:1])
    assert probe(0, one, "arrivals")["results"]
    assert not probe(0, one, "departures")["results"]

if __name__ == "__main__":
    check_empty()
    raise SystemExit(main())
