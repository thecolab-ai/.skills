"""Offline checks on small trimmed NOAA responses captured on 22 December 2026."""
import argparse
import contextlib
import io
import json
import tempfile
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from unittest import mock

import cli
import climate
import support
from support import SkillError

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
FLOOD = (FIXTURES / "daily-flood.csv").read_bytes()
HOURLY = (FIXTURES / "hourly-dunedin.psv").read_bytes()
SEARCH = (FIXTURES / "search-daily.json").read_bytes()
AUCKLAND, DUNEDIN = "NZM00093110", "NZM00093891"
# Real Invercargill rows: NOAA's H flag on a zero means "0, or an amount that could not be calculated".
AMBIGUOUS = b'''"STATION","DATE","PRCP","PRCP_ATTRIBUTES","TAVG","TAVG_ATTRIBUTES","TMAX","TMAX_ATTRIBUTES","TMIN","TMIN_ATTRIBUTES"
"NZ000093844","2026-11-23","0.0","H,,2","18.6","H,,2","25.3","H,,2","14.4","H,,2"
"NZ000093844","2026-11-25","0.2","H,,2",,,,,,
'''


def expect(code, action, *args):
    try:
        action(*args)
    except SkillError as exc:
        assert exc.code == code, (code, exc.code, str(exc))
        return str(exc)
    raise AssertionError(f"expected exit code {code}")


def run(argv, answer):
    """Run the CLI offline. answer(url) returns bytes or raises an nzfetch error."""
    urls = []

    def fake(url, **kwargs):
        urls.append(url)
        assert "@" not in kwargs["headers"]["User-Agent"]
        return answer(url), "", url

    out = io.StringIO()
    with tempfile.TemporaryDirectory() as folder, mock.patch.object(support, "CACHE", Path(folder)), \
            mock.patch.object(support.nzfetch, "fetch_bytes", fake), \
            mock.patch.object(cli, "nz_today", lambda *_: date(2026, 12, 22)), contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    return code, json.loads(out.getvalue()), urls


def check_daily():
    result = climate.parse_daily(FLOOD, AUCKLAND, date(2023, 1, 24), date(2023, 1, 31))
    rain = result["summary"]["rain_mm"]
    # 24 and 31 January are absent, and the 238.5 mm flood day failed NOAA's outlier check.
    assert (rain["days_with_data"], rain["days_without_data"], rain["days_reported_but_not_used"]) == (5, 3, 1)
    assert rain["total_mm_of_days_with_data"] == 65.7
    assert rain["dates_without_data"] == ["2023-01-24", "2023-01-27", "2023-01-31"]
    assert rain["reported_but_not_used"] == [
        {"date": "2023-01-27", "reported_value": 238.5, "reason": "failed climatological outlier check"}]
    rows = {row["date"]: row for row in result["days"]}
    assert len(rows) == 8 and rows["2023-01-24"]["rain_mm"] is None and rows["2023-01-25"]["rain_mm"] == 0.0
    assert rows["2023-01-27"]["rain_mm"] is None and "238.5" in rows["2023-01-27"]["notes"][0]
    assert rows["2023-01-27"]["temp_max_c"] is None and rows["2023-01-27"]["temp_min_c"] == 17.1
    assert result["coverage"]["status"] == "partial"

    unclear = climate.parse_daily(AMBIGUOUS, "NZ000093844", date(2026, 11, 23), date(2026, 11, 25))
    rain = unclear["summary"]["rain_mm"]
    assert rain["days_with_data"] == 1 and rain["total_mm_of_days_with_data"] == 0.2
    assert unclear["days"][0]["rain_mm"] is None and "could not be calculated" in rain["reported_but_not_used"][0]["reason"]
    partial = FLOOD.replace(b'"39.1",",,S"', b'"39.1","A,,S"')
    part = climate.parse_daily(partial, AUCKLAND, date(2023, 1, 25), date(2023, 1, 30))
    assert part["summary"]["rain_mm"]["part_day_dates"] == ["2023-01-26"]
    # Regression: one six-hour rain report was called a complete day.
    day = (AUCKLAND, date(2023, 1, 26), date(2023, 1, 26))
    one_day = [b"".join(line for line in body.splitlines(True) if b'"DATE"' in line or b"2023-01-26" in line) for body in (FLOOD, partial)]
    whole, part = (climate.parse_daily(body, *day) for body in one_day)
    assert "warning" not in whole["summary"]["rain_mm"] and whole["summary"]["rain_mm"]["days_with_full_day_data"] == 1
    rain = part["summary"]["rain_mm"]
    assert part["coverage"]["status"] == "partial" and part["coverage"]["days_with_rain_for_part_of_the_day"] == 1
    assert (rain["total_mm_of_days_with_data"], rain["days_with_data"], rain["days_with_full_day_data"]) == (39.1, 1, 0)
    assert rain["highest"] == {"value": 39.1, "date": "2023-01-26", "part_of_day_only": "one 6-hour report"} and "too low" in rain["warning"]
    for summary_only in (False, True):
        record = {"name": "Auckland", "station": AUCKLAND, "from": "2023-01-26", "to": "2023-01-26", **part}
        if summary_only:
            del record["days"]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.print_daily(record)
        text = out.getvalue()
        assert ": partial" in text and "1 of them for part of the day only" in text and "too low" in text, text
        assert "39.1 on 2023-01-26 (part of the day only)" in text and ("39.1*" in text) is not summary_only, text


def check_daily_failures():
    span = (AUCKLAND, date(2023, 1, 25), date(2023, 1, 30))
    header = FLOOD.splitlines()[0] + b"\n"
    assert "not zero rain" in expect(5, climate.parse_daily, header, *span)
    expect(6, climate.parse_daily, FLOOD.replace(b'"PRCP"', b'"RAIN"', 1), *span)
    expect(6, climate.parse_daily, FLOOD.replace(b'"24.8"', b'"248"', 1), *span)  # tenths of a degree
    expect(6, climate.parse_daily, FLOOD.replace(b'"39.1"', b'"wet"', 1), *span)
    expect(6, climate.parse_daily, FLOOD, "NZ000093844", *span[1:])
    expect(6, climate.parse_daily, FLOOD, AUCKLAND, date(2023, 1, 26), date(2023, 1, 27))
    expect(6, climate.parse_daily, b"<html>down</html>", *span)
    # Regression: a file cut off part-way gave a day's missing values as gaps in the record, or a traceback.
    whole = FLOOD.rstrip(b"\n")
    assert "missing" in expect(6, climate.parse_daily, whole, *span)
    assert "missing" in expect(6, climate.parse_daily, whole[:whole.rindex(b"\n") + 28], *span)


def check_hourly():
    day = date(2026, 10, 8)
    result = climate.parse_hourly([HOURLY], DUNEDIN, day, day)
    coverage = result["coverage"]
    # The trimmed file starts at 20:00 UTC, which is 9 am on 8 October in NZ daylight time.
    assert coverage["hours_in_range"] == 24 and coverage["status"] == "partial"
    assert result["hours"][0]["time_local"] == "2026-10-08T09:00+13:00" == coverage["first_observation_local"]
    assert result["hours"][-1]["time_utc"] == "2026-10-08T10:00:00Z"
    assert coverage["hours_with_an_observation"] == 13  # 15 hours of file, two of them missing
    six = next(row for row in result["hours"] if row["time_utc"] == "2026-10-08T06:00:00Z")
    assert {"mm": 11.0, "period_hours": None, "source_field": "precipitation"} in six["rain_reports"]
    rain = result["summary"]["rain_reports"]
    assert rain["reports"] and not any("mm" in key or "total" in key for key in rain) and "rain_reports" in coverage["fields_with_hours_missing"], rain
    assert result["summary"]["wind_gust_ms"]["hours_with_data"] == 0

    lines = HOURLY.decode().splitlines()
    names = lines[0].split("|")
    row = lines[3].split("|")
    row[names.index("temperature_Quality_Code")] = "3"
    flagged = climate.parse_hourly(["\n".join([lines[0], "|".join(row), lines[4], ""]).encode()], DUNEDIN, day, day)
    assert flagged["hours"][0]["temperature_c"] is None
    assert flagged["hours"][0]["reported_but_not_used"][0]["quality_code"] == "3"
    assert flagged["summary"]["temperature_c"]["values_not_used"] == 1
    assert climate._failed("5", "220") and not climate._failed("5", "335") and climate._failed("k", "335") and not climate._failed("1", "335")

    # The day the clocks go forward has 23 hours.
    spring = climate.parse_hourly([HOURLY], DUNEDIN, date(2026, 9, 27), day)
    assert spring["coverage"]["hours_in_range"] == 12 * 24 - 1
    assert spring["coverage"]["days_without_any_observation"] == ["2026-09-27/2026-10-07"]
    check_hour_counts()
    # Regression: the same for an hourly file, cut before the coordinates, in the readings, and at the last character.
    last = HOURLY.rstrip(b"\n").rindex(b"\n") + 1
    for cut in (last + 20, last + 120, len(HOURLY.rstrip(b"\n"))):
        assert "missing" in expect(6, climate.parse_hourly, [HOURLY[:cut]], DUNEDIN, day, day)
    expect(5, climate.parse_hourly, [HOURLY], DUNEDIN, date(2026, 1, 1), date(2026, 1, 2))
    expect(6, climate.parse_hourly, [HOURLY.replace(b"|temperature|", b"|temp|", 1)], DUNEDIN, day, day)
    expect(6, climate.parse_hourly, [HOURLY], AUCKLAND, day, day)
    assert climate.station_zone(-43.8, -176.5) == "Pacific/Chatham" and climate.station_zone(-29.25, -177.9) == "Pacific/Auckland"


def hourly_file(station, lat, lon, times):
    """A file reporting the same Dunedin values at each UTC time given."""
    lines = HOURLY.decode().splitlines()
    names, template = lines[0].split("|"), lines[1].split("|")
    rows = [lines[0]]
    for time in times:
        row = list(template)
        for name, value in (("STATION", station), ("LATITUDE", lat), ("LONGITUDE", lon), ("DATE", time.strftime("%Y-%m-%dT%H:%M:%S"))):
            row[names.index(name)] = value
        rows.append("|".join(row))
    return ("\n".join(rows) + "\n").encode()


def every_hour(first, last):
    return [first + timedelta(hours=offset) for offset in range(int((last - first).total_seconds() // 3600))]


def check_rain_coverage(place, day, times):
    """Regression: a day with rain reports at only three times was "complete", and --summary said nothing about rain."""
    def rained(reports):
        lines = hourly_file(*place, times).decode().splitlines()
        names = lines[0].split("|")
        for number, column, code in reports:  # the row's place in the day, the rain field, its quality code
            row = lines[number].split("|")
            row[names.index(column)], row[names.index(f"{column}_Quality_Code")] = "1.5", code
            lines[number] = "|".join(row)
        result = climate.parse_hourly([("\n".join(lines) + "\n").encode()], place[0], day, day)
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown):
            cli.print_hourly({"station": place[0], "from": day, "to": day, "years_without_a_file": [], **result, "hours": []})
        return result["coverage"], result["summary"]["rain_reports"], shown.getvalue()

    # Rows fall at 00:00, 00:45, 01:45 and on, so row 8 is 06:45 and row 14 is 12:45.
    coverage, rain, text = rained([(8, "precipitation_6_hour", "1"), (14, "precipitation_6_hour", "1"), (14, "precipitation_12_hour", "1")])
    assert coverage["status"] == "partial" and coverage["fields_with_hours_missing"] == ["rain_reports"], coverage
    assert (rain["reports"], rain["hours_covered"], rain["hours_not_covered"]) == (3, 12.0, 12.0) and "unknown, not zero" in rain["warning"], rain
    assert "covering 12.0 of its 24.0 hours" in text, text
    # A period reaching back before the range counts only from its start.
    assert rained([(2, "precipitation_24_hour", "1")])[1]["hours_covered"] == 0.8
    # The field with no stated period covers nothing for certain, and a suspect value is not used.
    _, rain, _ = rained([(8, "precipitation", "1"), (14, "precipitation_6_hour", "3")])
    assert (rain["reports"], rain["reports_without_a_stated_period"], rain["hours_covered"], rain["values_not_used"]) == (1, 1, 0.0, 1), rain
    assert "not dry" in rained([])[1]["warning"]
    # Regression: the report that closes the day is timed at or after midnight. It was dropped, so no day was ever fully covered.
    midnight = datetime(day.year, day.month, day.day, tzinfo=ZoneInfo("Pacific/Chatham")).astimezone(timezone.utc) + timedelta(days=1)
    times = [*times[:25], midnight, midnight + timedelta(hours=6), midnight + timedelta(hours=24)]
    at = lambda hours: (midnight + timedelta(hours=hours)).astimezone(ZoneInfo("Pacific/Chatham")).isoformat(timespec="minutes")
    coverage, rain, text = rained([(26, "precipitation_24_hour", "1")])
    assert (rain["hours_covered"], rain["hours_not_covered"], rain["reports"]) == (24.0, 0.0, 0) and "warning" not in rain, rain
    assert rain["reports_after_the_range"] == [{"time_local": at(0), "mm": 1.5, "period_hours": 24, "source_field": "precipitation_24_hour"}], rain
    assert coverage["status"] == "complete" and "24.0 hours covered, 0.0 not" in text and "also 1.5 mm in the 24 hours to" in text, text
    # Six hours past midnight, a 12-hour report covers this day's last six, and a 6-hour one none of it. A day later, none does.
    _, rain, _ = rained([(27, "precipitation_12_hour", "1"), (27, "precipitation_6_hour", "1"), (28, "precipitation_24_hour", "1")])
    assert (rain["hours_covered"], [r["period_hours"] for r in rain["reports_after_the_range"]]) == (6.0, [12]), rain
    assert rained([(26, "precipitation_6_hour", "3")])[1]["hours_covered"] == 0.0, "a suspect value covers nothing"
    assert len(climate.parse_hourly([hourly_file(*place, times)], place[0], day, day)["hours"]) == 25, "no row from after the range"
    # Regression: with no observation inside the range, the report that speaks for it was thrown away.
    times = [midnight + timedelta(hours=12)]
    coverage, rain, text = rained([(1, "precipitation_24_hour", "1")])
    assert (coverage["status"], coverage["hours_with_an_observation"], coverage["first_observation_local"]) == ("partial", 0, None), coverage
    assert (rain["reports"], rain["hours_covered"], rain["hours_not_covered"]) == (0, 12.0, 12.0) and "None" not in text, (rain, text)
    assert "0 of 24 hours have an observation. That means unknown" in text and "also 1.5 mm in the 24 hours to" in text, text
    assert "not calm or dry" in expect(5, climate.parse_hourly, [hourly_file(*place, times)], place[0], day, day)


def check_hour_counts():
    """Regression: a Chatham day counted 25 observed hours of 24, and -1 hours without data."""
    chatham = ("NZM00093986", "-43.95", "-176.5667")
    day = date(2026, 12, 22)
    # Local midnight is 10:15 UTC; the hourly reports fall at 45 minutes past each local hour.
    midnight = datetime(2026, 12, 21, 10, 15, tzinfo=timezone.utc)
    times = [midnight, *every_hour(datetime(2026, 12, 21, 11, tzinfo=timezone.utc), datetime(2026, 12, 22, 11, tzinfo=timezone.utc))]
    result = climate.parse_hourly([hourly_file(*chatham, times)], chatham[0], day, day)
    assert result["time_zone"] == "Pacific/Chatham" and result["hours"][-1]["time_local"] == "2026-12-22T23:45+13:45"
    coverage, temperature = result["coverage"], result["summary"]["temperature_c"]
    assert (coverage["hours_in_range"], coverage["hours_with_an_observation"]) == (24, 24), coverage
    # Every weather value is there each hour, but no report says what rain fell.
    assert (temperature["hours_with_data"], temperature["hours_without_data"], coverage["status"]) == (24, 0, "partial"), temperature
    assert coverage["fields_with_hours_missing"] == ["rain_reports"], coverage
    check_rain_coverage(chatham, day, times)
    # One missing report leaves one hour without data, wherever the clocks stand.
    gappy = climate.parse_hourly([hourly_file(*chatham, times[:5] + times[6:])], chatham[0], day, day)
    assert gappy["summary"]["temperature_c"]["hours_without_data"] == 1 and gappy["coverage"]["status"] == "partial"
    # Regression: a day was "complete" when every hour had a temperature, though wind speed was missing for two.
    lines = hourly_file(*chatham, times).decode().splitlines()
    names = lines[0].split("|")
    for number in (7, 8):
        row = lines[number].split("|")
        row[names.index("wind_speed")] = ""
        lines[number] = "|".join(row)
    windless = climate.parse_hourly([("\n".join(lines) + "\n").encode()], chatham[0], day, day)
    assert windless["coverage"]["status"] == "partial" and windless["coverage"]["fields_with_hours_missing"] == ["wind_speed_ms", "rain_reports"], windless["coverage"]
    shown = io.StringIO()
    with contextlib.redirect_stdout(shown):
        cli.print_hourly({"station": chatham[0], "from": day, "to": day, "years_without_a_file": [], **windless})
    assert "Hours missing for: wind_speed_ms, rain_reports" in shown.getvalue() and "wind_speed_ms: 22 of 24 hours" in shown.getvalue(), shown.getvalue()
    # Daylight saving starts on 27 September 2026 (23 hours) and ends on 5 April 2026 (25 hours).
    for station, lat, lon, zone in ((DUNEDIN, "-45.9167", "170.1833", "Pacific/Auckland"), (*chatham, "Pacific/Chatham")):
        for change, length in ((date(2026, 9, 27), 23), (date(2026, 4, 5), 25)):
            local = ZoneInfo(zone)
            first = datetime(change.year, change.month, change.day, tzinfo=local).astimezone(timezone.utc)
            after = change + timedelta(days=1)
            last = datetime(after.year, after.month, after.day, tzinfo=local).astimezone(timezone.utc)
            result = climate.parse_hourly([hourly_file(station, lat, lon, every_hour(first, last))], station, change, change)
            coverage, temperature = result["coverage"], result["summary"]["temperature_c"]
            assert (coverage["hours_in_range"], coverage["hours_with_an_observation"]) == (length, length), (station, change, coverage)
            assert (temperature["hours_without_data"], coverage["fields_with_hours_missing"]) == (0, ["rain_reports"]), (station, change, temperature)
            assert result["summary"]["rain_reports"]["hours_not_covered"] == length, (station, change, result["summary"]["rain_reports"])


def check_stations():
    found = climate.parse_stations(SEARCH, "daily")
    assert {row["station"] for row in found} == {"NZ000093012", AUCKLAND, "NZ000937470"}  # Norfolk Island dropped
    kaitaia = next(row for row in found if row["station"] == "NZ000093012")
    assert kaitaia["elements"]["rain_mm"]["to"] == "1998-12-28" and kaitaia["to"] == "2025-08-24"
    assert "returned 4" in expect(6, climate.parse_stations, SEARCH.replace(b'"count": 4', b'"count": 40'), "daily")
    expect(6, climate.parse_stations, b'{"hits": []}', "daily")
    assert 490 < climate.distance_km(-36.85, 174.76, -41.29, 174.78) < 500


def check_cli():
    empty = b'{"count": 0, "results": []}'

    def answer(url):
        if "/search/" in url:
            return empty if "-180" in url else SEARCH
        if "/psv/" in url:
            if "_2026.psv" in url:
                return HOURLY
            raise support.nzfetch.FetchError(f"HTTP 404 from {url}")
        return FLOOD

    code, payload, urls = run(["daily", "--station", AUCKLAND, "--from", "2023-01-25", "--to", "2023-01-30", "--summary"], answer)
    record = payload["results"][0]
    assert code == 0 and len(urls) == 3 and "days" not in record and record["coverage"]["days_with_data"]["rain_mm"] == 5
    assert payload["meta"]["latest_data"] == "2023-01-30" and "licence" not in payload["meta"]
    code, payload, _ = run(["hourly", "--station", DUNEDIN, "--from", "2026-10-08", "--to", "2026-10-08"], answer)
    assert code == 0 and payload["meta"]["licence"] == "CC0-1.0"
    code, payload, _ = run(["hourly", "--station", DUNEDIN, "--from", "2025-12-30", "--to", "2026-10-08"], answer)
    assert code == 0 and payload["results"][0]["years_without_a_file"] == [2025]
    code, payload, _ = run(["hourly", "--station", DUNEDIN, "--from", "2020-01-05", "--to", "2020-01-06"], answer)
    assert code == 5 and payload["results"] == [] and "no hourly file" in payload["error"]["message"]
    code, payload, _ = run(["stations", "--dataset", "daily", "--lat", "-44.5", "--lon", "169.9", "--limit", "1"], answer)
    record = payload["results"][0]
    assert (record["matching"], record["returned"], record["stations"][0]["station"]) == (3, 1, "NZ000937470")

    # IDs with a digit in third place are the older half of the daily list. Kaitaia has no 2026 data: unknown, not zero.
    header = FLOOD.splitlines()[0] + b"\n"
    code, payload, _ = run(["daily", "--station", "NZ000093012", "--from", "2026-01-01", "--to", "2026-02-22"],
                           lambda url: answer(url) if "/search/" in url else header)
    assert code == 5 and "not zero rain" in payload["error"]["message"], payload

    dates = ["--from", "2026-01-01", "--to", "2026-01-02"]
    for argv in (
        ["daily", "--station", DUNEDIN, *dates],  # hourly only
        ["daily", "--station", "Auckland", *dates],
        ["daily", "--station", "ASN00066062", *dates],
        ["daily", "--station", AUCKLAND, "--from", "2026-01-02", "--to", "2026-01-01"],
        ["daily", "--station", AUCKLAND, "--from", "2026-12-01", "--to", "2027-01-01"],
        ["hourly", "--station", DUNEDIN, "--from", "2024-01-01", "--to", "2026-01-01"],
        ["stations", "--search", "atlantis"], ["stations", "--lat", "-41"], ["stations", "--year", "2030"],
    ):
        code, payload, _ = run(argv, answer)
        assert code == 2 and payload["error"]["type"] == "invalid_input" and payload["results"] == [], argv

    # The Chathams reach a new day 45 minutes before Auckland, so their today is not the future.
    with mock.patch.object(cli, "datetime", mock.Mock(now=datetime(2026, 12, 22, 10, 30, tzinfo=timezone.utc).astimezone)):
        cli.check_range(argparse.Namespace(station=DUNEDIN, start=date(2026, 12, 20), end=date(2026, 12, 23)))

    def blocked(url):
        raise support.nzfetch.RateLimited("busy", retry_after="120")

    # Regression: a broken reply was kept for a day, so runs went on failing after NOAA had recovered.
    day = ["--station", DUNEDIN, "--from", "2026-10-08", "--to", "2026-10-08", "--json"]
    busy, cut_off = b"<html>busy</html>", HOURLY[:-2000]
    for argv, bad in ((["stations", "--json"], busy), (["daily", *day], busy), (["hourly", *day], busy), (["hourly", *day], cut_off)):
        asked = []

        def broken(url, **_):
            asked.append(url)
            good = argv[0] == "daily" and "/search/" in url
            return (empty if "-180" in url else SEARCH.replace(b"NZM00093110", DUNEDIN.encode())) if good else bad, "", url

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(support, "CACHE", Path(folder)), mock.patch.object(support.nzfetch, "fetch_bytes", broken), \
                mock.patch.object(cli, "nz_today", lambda *_: date(2026, 12, 22)), contextlib.redirect_stdout(io.StringIO()):
            codes = [cli.main(argv), cli.main(argv)]
        assert codes == [6, 6] and asked.count(asked[-1]) == 2, (argv, codes, asked)

    code, payload, _ = run(["stations"], blocked)
    assert code == 4 and payload["error"]["type"] == "blocked" and payload["error"]["retry_after"] == "120"

    def down(url):
        failure = support.nzfetch.FetchError("HTTP 503")
        failure.retry_after = "120"
        raise failure

    code, payload, _ = run(["stations"], down)
    assert code == 5 and payload["error"]["retry_after"] == "120"
    assert run(["stations"], lambda url: empty)[0] == 5


CHECKS = (check_daily, check_daily_failures, check_hourly, check_stations, check_cli)


def check_years_one_by_one():
    """Regression: every year was fetched before any was checked, so a bad year stayed saved when a later one was down."""
    argv = ["hourly", "--station", DUNEDIN, "--from", "2025-12-31", "--to", "2026-10-09"]

    def answer(url):
        if "_2026" in url:
            raise support.nzfetch.FetchError("HTTP 503")
        return b"down for maintenance"

    out = io.StringIO()
    with tempfile.TemporaryDirectory() as folder, mock.patch.object(support, "CACHE", Path(folder)), \
            mock.patch.object(support.nzfetch, "fetch_bytes", lambda url, **_: (answer(url), "", url)), \
            mock.patch.object(cli, "nz_today", lambda *_: date(2026, 12, 22)), contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
        left = list(Path(folder).glob("*.json"))
    assert code == 6 and "_2025.psv" in out.getvalue() and not left, (code, out.getvalue(), left)


def check_the_last_day_of_a_year():
    """Regression: 31 December's rain is also in the next year's file, which was not asked for or mentioned."""
    def year_file(times):
        lines = hourly_file(DUNEDIN, "-45.9167", "170.1833", times).decode().splitlines()
        names = lines[0].split("|")
        for number in range(1, len(lines)):
            row = lines[number].split("|")
            row[names.index("precipitation_24_hour")], row[names.index("precipitation_24_hour_Quality_Code")] = "1.3", "1"
            lines[number] = "|".join(row)
        return ("\n".join(lines) + "\n").encode()

    files = {"_2024.psv": year_file([datetime(2024, 12, 30, 12, tzinfo=timezone.utc)]), "_2025.psv": year_file([datetime(2025, 1, 1, tzinfo=timezone.utc)])}
    argv = ["hourly", "--station", DUNEDIN, "--from", "2024-12-31", "--to", "2024-12-31"]
    code, payload, _ = run(argv, lambda url: files[url[-9:]])
    record = payload["results"][0]
    late = record["summary"]["rain_reports"]["reports_after_the_range"]
    assert code == 0 and [row["time_local"] for row in late] == ["2025-01-01T13:00+13:00"] and len(record["source_files"]) == 2, record

    # Regression: the answer was dated by its last observation, or not at all, though it held a newer rain report.
    quiet = {**files, "_2024.psv": year_file([datetime(2024, 12, 29, tzinfo=timezone.utc)])}
    busy = {**files, "_2024.psv": year_file([datetime(2024, 12, 31, 3, tzinfo=timezone.utc)])}
    for source, last in ((quiet, None), (busy, "2024-12-31T16:00+13:00")):
        code, payload, _ = run(argv, lambda url: source[url[-9:]])
        assert code == 0 and payload["results"][0]["coverage"]["last_observation_local"] == last, payload
        assert payload["meta"]["latest_data"] == "2025-01-01T13:00+13:00", payload["meta"]
        assert run(["hourly", "--station", DUNEDIN, "--from", "2023-12-31", "--to", "2024-12-31"], lambda url: source[url[-9:]])[0] == 2, "367 days"

    def none_yet(url):
        if "_2025" in url:
            raise support.nzfetch.FetchError(f"HTTP 404 from {url}")
        return files["_2024.psv"]
    code, payload, _ = run(argv, none_yet)
    assert code == 0 and payload["results"][0]["years_without_a_file"] == [2025], payload


def check_a_saved_reply_has_no_wait():
    """Regression: a bad saved file for one year was reported with the wait another year's request had been given."""
    def answer(url, **_):  # as nzfetch leaves it when the source asked for a wait, then answered
        support.nzfetch._latest.wait = mock.Mock(left=lambda: "120")
        return HOURLY.replace(b"_2026", b"_2025"), "", url

    argv, out = ["hourly", "--station", DUNEDIN, "--from", "2026-01-01", "--to", "2026-10-09", "--json"], io.StringIO()
    with tempfile.TemporaryDirectory() as folder, mock.patch.object(support, "CACHE", Path(folder)), \
            mock.patch.object(support.nzfetch, "fetch_bytes", answer), \
            mock.patch.object(cli, "nz_today", lambda *_: date(2026, 12, 22)), contextlib.redirect_stdout(out):
        url = f"{cli.HOURLY_URL}/2026/psv/GHCNh_{DUNEDIN}_2026.psv"
        support._save(support._saved_at(url), url, b"<html>busy</html>", datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"))
        code = cli.main(argv)
    error = json.loads(out.getvalue())["error"]
    support.nzfetch.forget_wait()
    assert code == 6 and "retry_after" not in error, error


def check_all():
    check_years_one_by_one()
    check_a_saved_reply_has_no_wait()
    check_the_last_day_of_a_year()
    for check in CHECKS:
        check()
    return [check.__name__ for check in CHECKS]
