#!/usr/bin/env python3
"""Exercise the range download, GTFS joins and error envelopes offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, archive, fixtures

BOARD = ("departures", "20951")


def check(code, *argv, plain=False, sample=None, failure=None, corrupt=False, short=False,
          catalogue=cli.CATALOGUE, final=cli.URL, day=23):
    raw = archive(sample if sample is not None else json.loads(SAMPLE.read_text()))
    if corrupt:
        raw = raw.replace(b"Manly", b"Xanly", 1)
    result = dict(name="timetables-complete-gtfs", resources=[dict(url=cli.URL, size=len(raw))])

    def fetch(url, **kw):
        if url == cli.CATALOGUE:
            if failure:
                raise failure
            return json.dumps(dict(success=True, result=result)).encode(), "", catalogue
        assert url == cli.URL
        start, end = map(int, kw["headers"]["Range"].removeprefix("bytes=").split("-"))
        assert kw["max_bytes"] == end + 1 - start
        return raw[start:end + (0 if short else 1)], "application/zip", final

    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
        cli.nzfetch, "fetch_bytes", side_effect=fetch
    ), patch.object(
        cli, "CHUNK", 1000
    ), redirect_stdout(out):
        clock.now.return_value = datetime(2026, 12, day, tzinfo=cli.ZoneInfo(cli.ZONE))
        flags = [] if plain or any(arg.startswith("--format") for arg in argv) else ["--json"]
        assert cli.main([*argv, *flags]) == code, out.getvalue()[:360]
    if plain:
        return out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    assert check(0, "stops", "Manly Wharf")["results"][0]["stop_id"] == "20951"
    assert check(0, "stops", "209573")["results"][0]["stop_id"] == "20951"
    assert check(0, "departures", " 20951 ")["meta"]["total"] == 2
    sample = json.loads(SAMPLE.read_text())
    sample["stops"].append(dict(sample["stops"][2], stop_name="Central Station, Platform 20",
                                stop_id="2000340", platform_code="20"))
    assert check(0, "stops", "Central Station Platform 2", sample=sample)["meta"]["total"] == 1
    assert check(0, "stops", "Central Station Platform 2", "--number-prefix",
                 sample=sample)["meta"]["total"] == 2
    assert check(0, "stops", "200060", sample=sample)["meta"]["total"] == 2
    check(2, "stops", "200060", "--bbox", "138,-35,139,-34", sample=sample)
    sample["stops"][6]["wheelchair_boarding"] = "2"
    sample["stop_times"][4]["stop_headsign"] = "Via Harbour"
    assert "wheelchair boarding inaccessible" in check(0, "stops", "Manly", plain=True, sample=sample)
    display = check(0, *BOARD, plain=True, sample=sample)
    assert "wheelchair boarding inaccessible" in display and "trip wheelchair access accessible" in display
    assert "Via Harbour" in display
    for table, position, changes in (
        ("stop_times", 4, {"stop_sequence": "?"}),
        ("stop_times", 4, {"stop_note": "unknown"}),
        ("trips", 2, {"route_id": "missing"}),
        ("trips", 2, {"service_id": ""}),
    ):
        sample = json.loads(SAMPLE.read_text())
        sample[table][position].update(changes)
        partial = check(0, *BOARD, sample=sample)
        assert [r["departure_time"] for r in partial["results"]] == ["06:20:00"]
        assert partial["meta"]["skipped_count"] == 1 and "ML0530" in str(partial["meta"]["warnings"])
    sample = json.loads(SAMPLE.read_text())
    sample["stop_times"].pop(5)
    assert "Skipped records 1" in check(0, *BOARD, sample=sample, plain=True)
    sample = json.loads(SAMPLE.read_text())
    sample["trips"].append(sample["trips"][2])
    assert check(0, *BOARD, sample=sample)["meta"]["skipped_count"] == 2
    for edit in ({"pickup_type": "0"}, {"pickup_type": "1"}, {"stop_id": "229351"}):
        sample = json.loads(SAMPLE.read_text())
        sample["stop_times"].append(dict(sample["stop_times"][4], **edit))
        data = check(0, *BOARD, sample=sample)
        assert [r["departure_time"] for r in data["results"]] == ["06:20:00"]
        assert data["meta"]["skipped_count"] == 1 and "ML0530" in str(data["meta"]["warnings"])
    sample = json.loads(SAMPLE.read_text())
    sample["calendar_dates"].append(dict(service_id="", date="20261223", exception_type="2"))
    check(6, *BOARD, sample=sample)
    sample = json.loads(SAMPLE.read_text())
    sample["stops"].append(dict(sample["stops"][6], location_type="?"))
    check(6, *BOARD, sample=sample)
    # A short duplicate row must not leave the full copy looking unique.
    sample = json.loads(SAMPLE.read_text())
    original = archive(sample)
    with cli.zipfile.ZipFile(io.BytesIO(original)) as feed:
        contents = {name: feed.read(name) for name in feed.namelist()}
    trip = sample["trips"][2]
    short_trip = ",".join(trip[k] for k in ("route_id", "service_id", "trip_id")).encode()
    for name, duplicate in (("stops.txt", b"20951"), ("notes.txt", b"FGate"),
                            ("calendar.txt", trip["service_id"].encode()), ("trips.txt", short_trip)):
        damaged = io.BytesIO()
        with cli.zipfile.ZipFile(damaged, "w") as feed:
            for path, body in contents.items():
                feed.writestr(path, body + (duplicate + b"\n" if path == name else b""))
        with patch(__name__ + ".archive", return_value=damaged.getvalue()):
            if name == "trips.txt":
                assert [r["departure_time"] for r in check(0, *BOARD)["results"]] == ["06:20:00"]
            else:
                check(6, *BOARD)
    sample = json.loads(SAMPLE.read_text())
    sample["stops"].append(sample["stops"][0])
    assert check(0, *BOARD, sample=sample)["meta"]["skipped_count"] == 2
    check(6, "departures", "229351", sample=sample)
    for changes in ({"stop_id": ""}, {"location_type": "?"}):
        sample = json.loads(SAMPLE.read_text())
        sample["stops"][0].update(changes)
        assert "Newcastle" in str(check(0, *BOARD, sample=sample)["meta"]["warnings"])
        check(6, "departures", "2000216", sample=sample)
    sample = json.loads(SAMPLE.read_text())
    sample["calendar"][0]["start_date"] = "broken"
    partial = check(0, "stops", "Manly", sample=sample)
    assert partial["meta"]["skipped_count"] == 1 and sample["calendar"][0]["service_id"] in str(partial["meta"]["warnings"])
    for stamp, flag in (("bad", "1"), ("20261223", "?")):
        sample = json.loads(SAMPLE.read_text())
        sample["calendar_dates"].append(dict(service_id=sample["trips"][4]["service_id"],
                                             date=stamp, exception_type=flag))
        partial = check(0, "departures", "229351", sample=sample)
        assert len(partial["results"]) == 1 and partial["meta"]["skipped_count"] == 1
    raw = io.BytesIO()
    with cli.zipfile.ZipFile(raw, "w") as feed:
        feed.writestr("notes.txt", "note_id,note_text\nodd\nok,Good\n")
        feed.writestr("calendar_dates.txt", "service_id,date,exception_type\na,20261223\nb,20261223,1\n")
        feed.writestr("stop_times.txt", "trip_id,stop_id\na\nb,valid\n")
    meta = {}
    with cli.zipfile.ZipFile(raw) as feed:
        assert list(cli.table(feed, "notes", "note_id note_text", meta)) == [{"note_id": "ok", "note_text": "Good"}]
    assert meta["skipped_count"] == 1 and "odd" in str(meta["warnings"])
    with cli.zipfile.ZipFile(raw) as feed:
        target = datetime(2026, 12, 23).date()
        regular = dict.fromkeys("ab", dict(start_date=target, end_date=target, wednesday="1"))
        assert cli.services(feed, regular, target, {}) == {"b"}
        active = dict.fromkeys("ab", {})
        assert len(list(cli.table(feed, "stop_times", "trip_id stop_id", {}, active))) == 1
        assert set(active) == {"b"}
    sample = json.loads(SAMPLE.read_text())
    sample["stops"][0]["stop_name"] = "O'Connell St"
    for query in ("O’Connell", "OConnell"):
        assert check(0, "stops", query, sample=sample)["results"]
    sample["stops"][0]["wheelchair_boarding"] = " "
    assert check(0, *BOARD, sample=sample)["meta"]["total"] == 2
    sample["stops"][6]["wheelchair_boarding"] = "?"
    sample["trips"][2]["wheelchair_accessible"] = "bad"
    data = check(0, *BOARD, sample=sample)
    assert data["meta"]["stop"]["wheelchair_boarding"] is None
    assert data["results"][0]["wheelchair_accessible"] is None and data["meta"]["partial"]
    assert len(data["meta"]["warnings"]) == 2
    sample["stops"][0]["stop_lon"] = ""
    check(6, "stops", "229351", sample=sample)
    check(6, "departures", "229351", sample=sample)
    sample["stop_times"][4]["departure_time"] = "bad"
    data = check(0, *BOARD, sample=sample)
    assert data["meta"]["skipped_count"] == 2 and "229351" in str(data["meta"]["warnings"])
    assert [r["departure_time"] for r in data["results"]] == ["06:20:00"]
    sample["stops"][0]["stop_id"] = "20951"
    check(6, *BOARD, sample=sample)
    check(2, "stops", "-")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    data = check(0, *BOARD)
    assert data["meta"]["service_date"] == "2026-12-23"
    assert "two minutes" in data["results"][0]["stop_note"]
    metro = check(0, "departures", "2067142")["results"][0]
    assert metro["frequency_based"] and metro["approximate"]
    point = check(0, "stops", "Manly", "--bbox", "151,-34,152,-33", "--format", "geojson")
    assert point["features"][0]["geometry"]["coordinates"] == [151.28379931, -33.80045862]
    check(0, "stops", "20951", "--format=json")
    check(2, "stops", "absent", "--format", "json")
    check(2, "departures", "11214")
    assert not check(0, "departures", "2000216")["results"]
    check(2, *BOARD, "--date", "2027-07-14")
    sample = json.loads(SAMPLE.read_text())
    sample["calendar_dates"].append(dict(service_id=sample["trips"][2]["service_id"],
                                         date="20261223", exception_type="2"))
    empty = check(0, *BOARD, sample=sample)
    assert empty["results"] == [] and "No scheduled pickups listed" in str(empty["meta"]["warnings"])
    assert "No scheduled pickups listed" in check(0, *BOARD, sample=sample, plain=True)
    inactive = json.loads(SAMPLE.read_text())
    for service in inactive["calendar"]:
        service["wednesday"] = "0"
    inactive["calendar_dates"] = []
    assert not check(0, *BOARD, sample=inactive)["results"]
    sample["calendar_dates"].pop()
    sample["stop_times"][4]["departure_time"] = "24:05:00"
    sample["stop_times"][6]["pickup_type"] = "1"
    sample["trips"][2]["trip_note"] = "FGate"
    data = check(0, *BOARD, sample=sample)
    assert [r["departure_time"] for r in data["results"]] == ["24:05:00"]
    assert "two minutes" in data["results"][0]["trip_note"]
    sample["trips"][2]["trip_note"] = "missing"
    check(6, *BOARD, sample=sample)
    none = json.loads(SAMPLE.with_name("no-pickups.json").read_text())
    empty = check(0, "departures", "207716", day=27, sample=none)
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    none["stop_times"].pop()
    check(6, "departures", "207716", day=27, sample=none)
    check(6, *BOARD, catalogue=cli.CATALOGUE.split("?")[0])
    check(6, *BOARD, final=cli.URL + ".old")
    check(0, *BOARD, catalogue=cli.CATALOGUE.replace("?", "/?"))
    check(6, *BOARD, corrupt=True)
    check(6, *BOARD, short=True)
    sample = json.loads(SAMPLE.read_text())
    for record in sample["calendar"]:
        record.update(start_date="20261001", end_date="20261222")
    assert "Expired" in check(0, "stops", "Manly Wharf", sample=sample)["meta"]["warnings"][0]
    check(6, *BOARD, sample=sample)
    sample = json.loads(SAMPLE.read_text())
    for stop in sample["stops"]:
        del stop["stop_name"]
    check(6, *BOARD, sample=sample)
    check(4, *BOARD, failure=cli.nzfetch.Blocked("blocked"))
    check(5, *BOARD, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, *BOARD, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
