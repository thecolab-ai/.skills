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
            patch.object(cli, "fetch_json", return_value=data, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = NOW
        code = cli.main([*args, "--json"])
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
    base = cli.URL.split("?")[0]
    for final, expected in ((base + "?days=14&route=both", 0), (base, 6), (base + "?days=14", 6),
                            (cli.URL + "&days=7", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(json.dumps(data).encode(), "application/json", final)), \
                redirect_stdout(io.StringIO()):
            assert cli.main(["--json"]) == expected
    found = probe(0, data, "--from", "devonport", "--date", "2025-01-01")
    assert found["meta"]["total"] == 1 and found["results"][0]["cancelled"]
    assert probe(0, data, "--from", " ‘Dēvon–port’ ", "--period", "NIGHT")["results"] == found["results"]
    assert probe(0, data, "--from", "dpo")["results"] == found["results"]
    assert probe(0, data, "--from", "DPO", "--date", "2025‑01–01")["results"] == found["results"]
    assert "Geelong" in probe(0, data, "--date", "2025-01-02")["meta"]["warning"]
    geelong, = probe(0, data, "--from", "GEX")["results"]
    assert (geelong["origin_code"], geelong["destination_code"]) == ("GEX", "DPO")
    empty = probe(0, data, "--from", "GEX", "--period", "day")
    assert not empty["results"] and "No day sailings listed from Geelong" in empty["meta"]["warning"]
    probe(2, data, "--period", "afternoon")
    with patch.object(cli, "fetch_json", return_value=data), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--from", "DPO"]) == 0
    assert "DPO to GEX" in out.getvalue()
    probe(2, data, "--from", "Hobart")
    assert not probe(0, data, "--date", "2025-01-02")["results"]
    probe(2, data, "--date", "bad")
    probe(6, dict(data, next="page2"))
    assert "older" in probe(0, dict(data, generated_at="2025-01-01T03:00:00+00:00"))["meta"]["warning"]
    probe(6, dict(data, directions={}))
    key = "geelong-to-devonport"
    # A misplaced second version of a day contradicts an apparently empty slot.
    duplicate = deepcopy(data)
    calendar = duplicate["directions"][key]["sailings"]
    calendar[-1] = deepcopy(calendar[0])
    calendar[0]["night"] = None
    probe(6, duplicate, "--from", "GEX", "--date", "2025-01-01", "--period", "night")
    assert probe(0, duplicate, "--from", "DPO")["results"] == found["results"]
    # strptime accepts single-digit hours. Comparing strings reverses these windows.
    odd = deepcopy(data)
    slot = odd["directions"][key]["sailings"][0]["night"]
    slot.update(checkin_start="2025-01-01T9:00:00", checkin_end="2025-01-01T10:00:00")
    assert len(probe(0, odd, "--from", "GEX")["results"]) == 1
    slot.update(checkin_start="2025-01-01T10:00:00", checkin_end="2025-01-01T9:00:00")
    probe(6, odd, "--from", "GEX")
    bad = deepcopy(data)
    bad["directions"][key]["departs_from_code"] = "DPO"
    probe(6, bad)
    bad = deepcopy(data)
    del bad["directions"][key]["sailings"][0]["day"]
    probe(6, bad, "--period", "day", "--from", "GEX")
    assert probe(0, bad, "--period", "night", "--from", "GEX")["meta"]["skipped_count"] == 1
    bad["directions"][key]["sailings"][0] = None
    partial = probe(0, bad)
    assert partial["meta"]["skipped"] == ["Geelong 2025-01-01 day", "Geelong 2025-01-01 night"]
    assert len(partial["results"]) == 1
    probe(6, bad, "--from", "Geelong", "--date", "2025-01-01")
    for change in (dict(cancelled="false"), dict(scheduled_depart=None), dict(status_label=""),
                   dict(checkin_start="2025-01-01T18:00:00", checkin_end="2025-01-01T17:00:00"),
                   dict(checkin_end="invalid"), dict(scheduled_arrive="2024-12-31T23:59:59")):
        bad = deepcopy(data)
        bad["directions"][key]["sailings"][0]["night"].update(change)
        partial = probe(0, bad)
        assert partial["meta"]["skipped"] == ["Geelong 2025-01-01 night"] and len(partial["results"]) == 1
    rows = data["directions"][key]["sailings"]
    rows[0]["day"] = dict(rows[0]["night"], scheduled_depart="2025-01-01T07:00:00",
                          scheduled_arrive="2025-01-01T17:00:00")
    assert probe(0, data)["results"][0]["period"] == "day"
    rows[-1] = rows[0]
    assert probe(0, data)["meta"]["skipped_count"] == 2
    probe(6, data, "--date", "2025-01-14")
    rows.pop()
    probe(6, data)
    probe(4, data, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, data, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, failure=cli.nzfetch.FetchError("timeout"))
    return 0


def check_empty_day():
    from datetime import timedelta

    path = Path(__file__).resolve().parents[1] / "tests/fixtures/empty-day.json"
    feed = json.loads(path.read_text())
    first = datetime.fromisoformat(feed["generated_at"])
    for route in feed["directions"].values():
        for i in range(2, 14):
            route["sailings"].append(dict(date=(first.date() + timedelta(days=i)).isoformat(),
                                           date_unix=feed["from_unix"] + i * 86400, day=None, night=None))
    with patch(__name__ + ".NOW", first):
        for extra in ([], ["--from", "Geelong"], ["--from", "Devonport"]):
            result = probe(0, feed, "--date", "2026-12-26", *extra)
            assert result["results"] == [] and "No sailings listed" in result["meta"]["warning"]
        assert len(probe(0, feed, "--date", "2026-12-27")["results"]) == 2
        record = feed["directions"]["geelong-to-devonport"]["sailings"][0]
        record["extra_slot"] = {}
        probe(6, feed, "--date", "2026-12-26")
        del record["extra_slot"], record["night"]
        probe(6, feed, "--date", "2026-12-26")
        probe(6, feed, "--date", "2026-12-26", "--from", "Geelong")
        other = probe(0, feed, "--date", "2026-12-26", "--from", "Devonport")
        assert not other["results"] and other["meta"]["partial"]
        probe(2, feed, "--date", "2026-12-25")


def check_empty_results():
    feed = fixture()
    for route in feed["directions"].values():
        for record in route["sailings"]:
            record.update(day=None, night=None)
        if any(d["sailings"][0]["night"] or d["sailings"][0]["day"] for d in feed["directions"].values()):
            partial = probe(0, feed)
            assert len(partial["results"]) == 1 and "No sailings listed" in partial["meta"]["warning"]
    for flags in (["--json"], []):
        with patch.object(cli, "fetch_json", side_effect=[feed]), redirect_stdout(io.StringIO()) as out:
            assert cli.main([*flags]) == 0
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No sailings listed" in out.getvalue()
    probe(2, feed, "--date", "2024-12-31")


if __name__ == "__main__":
    check_empty_day()
    check_empty_results()
    raise SystemExit(main())
