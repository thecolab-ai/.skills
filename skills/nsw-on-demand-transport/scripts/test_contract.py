#!/usr/bin/env python3
"""Test timetable exceptions, hub lookups, notice and failures offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, archive, fixtures


def sample():
    return json.loads(SAMPLE.read_text())


def check(code, *argv, data=None, failure=None, short=False, day=23, final=cli.URL, plain=False):
    raw = archive(data or sample())
    if short:
        raw = raw[:-30]
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
        cli.nzfetch, "fetch_bytes", return_value=(raw, "application/zip", final), side_effect=failure
    ), redirect_stdout(out):
        clock.now.return_value = datetime(2026, 12, day, tzinfo=cli.ZoneInfo(cli.ZONE))
        assert cli.main(list(argv) if plain else [*argv, "--json"]) == code, out.getvalue()[:360]
    if plain:
        return out.getvalue()
    result = json.loads(out.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.URL
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    for term in ("Narrabeen B Line", "Gem of the West Cafe"):
        assert check(0, "--area", term)["meta"]["returned"] == 2
    check(2, "--area", "-")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    data = check(0, "--area", "narrabeen")
    assert data["meta"]["total"] == 8 and data["meta"]["returned"] == 2
    assert data["meta"]["latest_data"] == "2026-12-04"
    outgoing, incoming = data["results"]
    assert outgoing["origin"] == incoming["destination"]
    assert outgoing["advance_notice"]["min_minutes"] == 30
    assert outgoing["advance_notice"]["max_minutes"] is None
    dubbo = check(0, "--route", "d22", "--area", "Tottenham")["results"]
    assert len(dubbo) == 2 and dubbo[0]["destination"]["end"] == "26:59:00"
    assert dubbo[0]["advance_notice"]["min_minutes"] == 0
    assert "3pm" in dubbo[0]["advance_notice"]["message"]
    check(2, "--area", "Unknown Stop")
    check(2, "--route", "D2")
    christmas = check(0, "--route", "D22", "--date", "2026-12-25")
    assert christmas["results"] == [] and christmas["meta"]["total"] == 2
    assert "No scheduled windows" in christmas["meta"]["note"]
    # A whole active service can lose both its trips and their windows.
    lost = sample()
    absent = {r["trip_id"] for r in lost["trips"] if r["service_id"] == "AA63"}
    for name in ("trips", "stop_times"):
        lost[name] = [r for r in lost[name] if r["trip_id"] not in absent]
    check(6, "--route", "D200", data=lost)
    remaining = check(0, "--route", "D22", data=lost)
    assert remaining["meta"]["partial"] and "AA63" in remaining["meta"]["note"]
    malformed = sample()
    malformed["locations.geojson"]["features"].append(None)
    assert check(0, data=malformed)["meta"]["skipped"] == 1
    check(2, "--operator", "—")
    check(2, "--operator", "Keoride", "--route", "D22")
    assert outgoing["advance_notice"]["phone_number"] is None and outgoing["wheelchair_accessible"] is None
    details = sample()
    for rule in details["booking_rules"]:
        rule["phone_number"] = "1800 000 000"
    for trip in details["trips"]:
        trip["wheelchair_accessible"] = "2"
    results = check(0, "--operator", "Kēor’ide", data=details)["results"]
    assert len(results) == 2 and results[0]["advance_notice"]["phone_number"] == "1800 000 000"
    assert results[0]["wheelchair_accessible"] == "2"
    text = check(0, "--operator", "Keoride", data=details, plain=True)
    assert "1800 000 000" in text and "Wheelchair access on trip no" in text
    details["trips"][0]["wheelchair_accessible"] = "9"
    assert check(0, data=details)["meta"]["skipped"] == 1
    check(2, "--date", "2028-01-01")
    # The published Christmas exception removes AA68. Keep only that service.
    closed = sample()
    for table in ("trips", "calendar", "calendar_dates"):
        closed[table] = [r for r in closed[table] if r["service_id"] == "AA68"]
    trips = {t["trip_id"] for t in closed["trips"]}
    closed["stop_times"] = [r for r in closed["stop_times"] if r["trip_id"] in trips]
    closed["routes"] = [r for r in closed["routes"] if r["route_short_name"] == "D200"]
    empty = check(0, "--date", "2026-12-25", data=closed)
    assert empty["results"] == [] and "No scheduled windows" in empty["meta"]["note"]
    check(2, "--route", "D99999", "--date", "2026-12-25", data=closed)
    check(2, "--area", "Unknown Stop", "--date", "2026-12-25", data=closed)
    assert not check(0, "--route", "D200", "--area", "Nārrabeen", "--date", "2026-12-25",
                     data=closed)["results"]
    closed["stop_times"].pop()
    check(6, "--date", "2026-12-25", data=closed)
    check(6, short=True)
    check(6, final=cli.URL.rsplit("/", 1)[0])
    check(0, final=cli.URL + "/")
    expired = sample()
    expired["feed_info"][0]["feed_end_date"] = "20261223"
    assert "Expired" in check(0, "--date", "2026-12-23", day=24, data=expired)["meta"]["note"]
    records = sample()
    records["feed_info"][0]["feed_end_date"] = "20261222"
    check(6, data=records)
    records = sample()
    lost = records["stop_times"].pop()
    partial = check(0, data=records)
    assert partial["meta"]["partial"] and partial["meta"]["skipped"] == 1
    assert partial["meta"]["returned"] == 7 and lost["trip_id"] in partial["meta"]["note"]
    check(6, "--route", "D22", "--date", "2026-12-25", data=records)
    records = sample()
    records["trips"].append(records["trips"][0])
    assert check(0, data=records)["meta"]["skipped"] == 2
    records = sample()
    records["stop_times"][0]["end_pickup_drop_off_window"] = "bad"
    good = check(0, data=records)
    assert good["meta"]["skipped"] == 1 and "Invalid service window" in good["meta"]["note"]
    records = sample()
    records["trips"][0]["service_id"] = "missing"
    assert check(0, data=records)["meta"]["returned"] == 7
    records = sample()
    for row in records["booking_rules"]:
        del row["message"]
    check(6, data=records)
    records = sample()
    records["calendar_dates"].append(records["calendar_dates"][0])
    check(6, "--date", "2026-12-25", data=records)
    records = sample()
    records["locations.geojson"]["features"].append(dict(id="nsw_1", properties=dict(stop_name="conflict")))
    remaining = check(0, data=records)
    assert remaining["meta"]["skipped"] == 9 and {r["route"] for r in remaining["results"]} == {"D22"}
    check(6, "--area", "Northern Beaches", data=records)
    records = sample()
    records["stops"].pop(0)
    remaining = check(0, data=records)
    assert "2101130" in remaining["meta"]["note"] and remaining["meta"]["returned"] == 6
    records = sample()
    records["booking_rules"].append(records["booking_rules"][0])
    assert check(0, data=records)["meta"]["returned"] == 6
    records = sample()
    records["trips"][0]["trip_id"] = ""
    assert check(0, data=records)["meta"]["returned"] == 7
    with cli.zipfile.ZipFile(io.BytesIO(), "w") as feed:
        feed.writestr("trips.txt", "trip_id,name\na,First\nb\nc,Last\n")
        skipped = []
        assert [r["trip_id"] for r in cli.table(feed, "trips", "trip_id name", skipped)] == ["a", "c"]
        assert len(skipped) == 1 and "trips line 3" in skipped[0]
    records = sample()
    records["routes"].append(dict(records["routes"][0], route_id="extra", route_short_name="D999"))
    assert "D999" in check(0, data=records)["meta"]["note"]
    check(6, "--route", "D999", data=records)
    check(4, failure=cli.nzfetch.Blocked("blocked"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
