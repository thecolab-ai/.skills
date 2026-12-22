"""Offline checks on small trimmed responses captured from both sources on 22 December 2026."""
import contextlib
import copy
import io
import json
import math
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import mock

import cli
import support
import weather
from support import SkillError

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
NOW = datetime(2026, 12, 22, 1, 30, tzinfo=timezone.utc)


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def expect(code, action, *args, **kwargs):
    try:
        action(*args, **kwargs)
    except SkillError as exc:
        assert exc.code == code, (code, exc.code, str(exc))
        return str(exc)
    raise AssertionError(f"expected exit code {code}")


def run(argv, body=None, error=None):
    """Run the CLI offline; return exit code, parsed JSON and the URLs asked for."""
    urls = []

    def fake(url, **kwargs):
        urls.append(url)
        assert kwargs["headers"]["User-Agent"].endswith("(+https://github.com/thecolab-ai/.skills)")
        assert "@" not in kwargs["headers"]["User-Agent"]
        if error:
            raise error
        return body, "application/json", url

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz)

    out = io.StringIO()
    with tempfile.TemporaryDirectory() as folder, mock.patch.object(support, "CACHE", Path(folder)), \
            mock.patch.object(support.nzfetch, "fetch_bytes", fake), mock.patch.object(cli, "datetime", Clock), \
            contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    return code, json.loads(out.getvalue()), urls


def check_forecast():
    raw = load("met-forecast.json")
    body = json.dumps(raw).encode()
    result = weather.parse_forecast(body, 240, "Pacific/Auckland", NOW)
    steps = {row["time_utc"]: row for row in result["steps"]}
    first = steps["2026-12-22T01:00:00Z"]
    assert first["time_local"] == "2026-12-22T14:00+13:00"
    assert (first["air_temperature_c"], first["wind_speed_ms"], first["precipitation_period_hours"]) == (16.2, 5.2, 1)
    assert steps["2026-12-24T17:00:00Z"]["precipitation_period_hours"] == 1
    assert steps["2026-12-24T18:00:00Z"]["precipitation_period_hours"] == 6
    last = steps["2026-12-31T12:00:00Z"]
    assert last["precipitation_mm"] is None and last["precipitation_period_hours"] is None
    assert result["coverage"]["steps_without_precipitation"] == 1
    # The forecast ends before the 240 hours asked for.
    assert result["coverage"]["status"] == "partial"

    # Regression: six hours asked of a forecast holding only its first hourly row read as complete.
    first_only = copy.deepcopy(raw)
    first_only["properties"]["timeseries"] = raw["properties"]["timeseries"][:1]
    one = weather.parse_forecast(json.dumps(first_only).encode(), 6, "Pacific/Auckland", NOW)
    assert (one["coverage"]["status"], one["coverage"]["steps"]) == ("partial", 1), one["coverage"]
    # Two hourly rows cover two hours, not three; the trimmed gap after them is missing data.
    assert weather.parse_forecast(body, 2, "Pacific/Auckland", NOW)["coverage"]["status"] == "complete"
    assert weather.parse_forecast(body, 3, "Pacific/Auckland", NOW)["coverage"]["status"] == "partial"
    # Hourly steps, then 6-hourly ones: a 6-hourly step stands for the six hours after it.
    series = [
        {"time": f"2026-12-22T{hour:02d}:00:00Z", "data": {**raw["properties"]["timeseries"][0]["data"]}}
        for hour in range(1, 6)
    ]
    for step in series:
        step["data"].pop("next_12_hours")
    six_hourly = {key: value for key, value in raw["properties"]["timeseries"][4]["data"].items()}
    series += [{"time": f"2026-12-22T{hour:02d}:00:00Z", "data": six_hourly} for hour in (6, 12)]
    series.append({"time": "2026-12-22T18:00:00Z", "data": {"instant": six_hourly["instant"]}})
    mixed = copy.deepcopy(raw)
    mixed["properties"]["timeseries"] = series
    mixed_body = json.dumps(mixed).encode()
    for hours, status in ((5, "complete"), (11, "complete"), (17, "complete"), (18, "partial")):
        got = weather.parse_forecast(mixed_body, hours, "Pacific/Auckland", NOW)["coverage"]["status"]
        assert got == status, (hours, got, status)
    gap = copy.deepcopy(mixed)
    del gap["properties"]["timeseries"][2]
    assert weather.parse_forecast(json.dumps(gap).encode(), 5, "Pacific/Auckland", NOW)["coverage"]["status"] == "partial"
    late = copy.deepcopy(mixed)
    del late["properties"]["timeseries"][0]
    assert weather.parse_forecast(json.dumps(late).encode(), 5, "Pacific/Auckland", NOW)["coverage"]["status"] == "partial"

    # Regression: coverage came from a 00:00 step that starts before the range, so it is not returned.
    outside = copy.deepcopy(raw)
    outside["properties"]["timeseries"] = [
        {"time": f"2026-12-22T{hour:02d}:00:00Z", "data": six_hourly} for hour in (0, 6)
    ]
    got = weather.parse_forecast(json.dumps(outside).encode(), 6, "Pacific/Auckland", NOW)
    assert [row["time_utc"] for row in got["steps"]] == ["2026-12-22T06:00:00Z"]
    assert got["coverage"]["status"] == "partial", got["coverage"]
    # Regression: a period or an instant with no values still counted as a forecast for its hours.
    for period in ({}, {"details": {}}, {"details": {"precipitation_amount": None}}, {"summary": {"symbol_code": "rain"}}):
        hollow = copy.deepcopy(raw)
        hollow["properties"]["timeseries"] = [{
            "time": "2026-12-22T01:00:00Z", "data": {"instant": six_hourly["instant"], "next_6_hours": period},
        }]
        got = weather.parse_forecast(json.dumps(hollow).encode(), 6, "Pacific/Auckland", NOW)["coverage"]
        assert (got["status"], got["steps_without_precipitation"]) == ("partial", 1), (period, got)
    blank = copy.deepcopy(mixed)
    blank["properties"]["timeseries"][2]["data"]["instant"] = {"details": {}}
    assert weather.parse_forecast(json.dumps(blank).encode(), 5, "Pacific/Auckland", NOW)["coverage"]["status"] == "partial"

    stale = datetime(2026, 12, 24, 2, tzinfo=timezone.utc)
    assert "stale" in expect(5, weather.parse_forecast, body, 48, "Pacific/Auckland", stale)
    changed = copy.deepcopy(raw)
    changed["properties"]["meta"]["units"]["wind_speed"] = "knots"
    expect(6, weather.parse_forecast, json.dumps(changed).encode(), 48, "Pacific/Auckland", NOW)
    empty = copy.deepcopy(raw)
    empty["properties"]["timeseries"] = []
    expect(5, weather.parse_forecast, json.dumps(empty).encode(), 48, "Pacific/Auckland", NOW)
    expect(6, weather.parse_forecast, b"<html>busy</html>", 48, "Pacific/Auckland", NOW)

    code, payload, urls = run(["forecast", "--lat", "-40.978765", "--lon", "175.636499", "--hours", "2"], body)
    assert code == 0 and len(urls) == 1 and "lat=-40.9787&lon=175.6364" in urls[0]
    assert payload["meta"]["latest_data"] == "2026-12-22T01:16:17Z" and "CC BY 4.0" in payload["meta"]["licence"]
    assert any("frost" in note for note in payload["results"][0]["notes"])


def check_history():
    raw = load("power-daily.json")
    body = json.dumps(raw).encode()
    span = (date(2026, 12, 15), date(2026, 12, 22))
    result = weather.parse_history(body, *span, lat=-40.9787, gdd_base=10, et0=True)
    rain = result["summary"]["rain_mm"]
    assert (rain["days_with_data"], rain["days_missing"], rain["latest_date"]) == (4, 4, "2026-12-18")
    assert rain["missing_dates"] == ["2026-12-19/2026-12-22"]
    assert rain["total_of_days_with_data"] == 4.0  # 3.27 + 0.3 + 0.22 + 0.16; -999 never counts
    assert result["days"][-1]["rain_mm"] is None and result["coverage"]["status"] == "partial"
    # Solar lags rain, so evapotranspiration is unknown on 18 December, not zero.
    row = result["days"][3]
    assert row["rain_mm"] == 0.16 and row["solar_mj_m2"] is None
    assert row["reference_evapotranspiration_mm_calculated"] is None
    assert row["growing_degree_days_calculated"] == 5.17  # (10.29 + 20.06) / 2 - 10, rounded

    # East of the date line POWER's solar date is one behind the local calendar date.
    shifted = weather.parse_history(body, date(2026, 12, 16), date(2026, 12, 17), shift_days=1, lat=-43.95)
    assert [day["rain_mm"] for day in shifted["days"]] == [3.27, 0.3]

    empty = copy.deepcopy(raw)
    for column in empty["properties"]["parameter"].values():
        column.update(dict.fromkeys(column, -999.0))
    expect(5, weather.parse_history, json.dumps(empty).encode(), *span, lat=-41)
    for path, value in ((("parameters", "PRECTOTCORR", "units"), "in/day"), (("header", "time_standard"), "UTC")):
        changed = copy.deepcopy(raw)
        node = changed
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value
        expect(6, weather.parse_history, json.dumps(changed).encode(), *span, lat=-41)
    renamed = copy.deepcopy(raw)
    renamed["properties"]["parameter"]["RAIN"] = renamed["properties"]["parameter"].pop("PRECTOTCORR")
    expect(6, weather.parse_history, json.dumps(renamed).encode(), *span, lat=-41)

    # Regression: before 1984 NASA leaves solar out of its answer, and the rest of the weather was thrown away with it.
    old = copy.deepcopy(raw)
    del old["properties"]["parameter"]["ALLSKY_SFC_SW_DWN"], old["parameters"]["ALLSKY_SFC_SW_DWN"]
    expect(6, weather.parse_history, json.dumps(old).encode(), *span, lat=-41)  # solar can't vanish from recent years
    for column in old["properties"]["parameter"].values():
        value = next(iter(column.values()))
        column.clear()
        column.update({"19810101": value, "19810102": value})
    early = ["--from", "1981-01-01", "--to", "1981-01-02", "--et0"]
    code, payload, urls = run(["history", "--lat", "-41.3", "--lon", "174.78", *early], json.dumps(old).encode())
    record = payload["results"][0]
    assert code == 0 and "start=19810101&end=19810102" in urls[0] and record["coverage"]["status"] == "partial", payload
    assert record["summary"]["rain_mm"]["days_with_data"] == 2 and record["summary"]["solar_mj_m2"]["days_with_data"] == 0, record["summary"]
    assert [row["reference_evapotranspiration_mm_calculated"] for row in record["days"]] == [None, None]
    assert any("no solar before 1984-01-01" in note for note in record["notes"])
    # Regression: in the Chathams the first date became 31 December 1980, which NASA refuses.
    code, payload, urls = run(["history", "--lat", "-43.95", "--lon", "-176.55", *early], json.dumps(old).encode())
    record = payload["results"][0]
    assert code == 0 and "start=19810101&end=19810101" in urls[0], (payload, urls)
    assert record["summary"]["rain_mm"]["missing_dates"] == ["1981-01-01"] and any("1981-01-01 is missing" in note for note in record["notes"]), record
    code, payload, urls = run(["history", "--lat", "-43.95", "--lon", "-176.55", "--from", "1981-01-01", "--to", "1981-01-01"])
    assert code == 2 and not urls and "starts on 1981-01-02 here" in payload["error"]["message"], payload

    argv = ["history", "--lat", "-43.95", "--lon", "-176.55", "--from", "2026-12-16", "--to", "2026-12-18", "--summary"]
    code, payload, urls = run(argv, body)
    assert code == 0 and len(urls) == 1 and "start=20261215&end=20261217" in urls[0]
    record = payload["results"][0]
    assert "days" not in record and record["calculated"] == {}
    assert any("24% low to 60% high" in note for note in record["notes"])
    assert weather.missing_ranges(["a", "b", "c", "d"], {"b"}) == ["a", "c/d"]


def check_formulas():
    # FAO Irrigation and Drainage Paper 56, example 18 (Brussels, 6 July): 3.9 mm/day.
    dew = 237.3 * math.log(1.409 / 0.6108) / (17.27 - math.log(1.409 / 0.6108))
    value = weather.reference_evapotranspiration(
        low=12.3, high=21.5, dew=dew, wind_2m=2.078, solar=22.07, pressure=100.1, lat=50.8, elevation=100, day_of_year=187,
    )
    assert abs(value - 3.9) < 0.05, value
    assert weather.growing_degree_days(5, 21, 10) == 3 and weather.growing_degree_days(2, 12, 10) == 0


def check_errors():
    point = ["--lat", "-41", "--lon", "175.5"]
    assert "negative" in expect(2, weather.check_point, 41.0, 175.5)
    for argv in (
        ["forecast", "--lat", "-33.8", "--lon", "151.2"],
        ["forecast", "--lat", "nan", "--lon", "175"],
        ["forecast", *point, "--hours", "0"],
        ["history", *point, "--from", "2026-12-20", "--to", "2026-12-10"],
        ["history", *point, "--from", "2026-12-20", "--to", "2027-01-10"],
        ["history", *point, "--from", "1979-01-01"],
        ["history", *point, "--from", "20261201"],
        ["history", *point, "--from", "2026-12-01", "--gdd-base", "nan"],
    ):
        code, payload, urls = run(argv, b"{}")
        assert code == 2 and payload["error"]["type"] == "invalid_input" and payload["results"] == [] and not urls, argv
    nzfetch = support.nzfetch
    for error, expected in (
        (nzfetch.RateLimited("busy", retry_after="60"), 4), (nzfetch.Blocked("wall"), 4), (nzfetch.FetchError("HTTP 500"), 5),
    ):
        code, payload, _ = run(["forecast", *point], error=error)
        assert code == expected and payload["results"] == [] and "network error" in payload["error"]["message"]
        assert expected == 5 or payload["error"]["type"] == "blocked"
    down = nzfetch.FetchError("HTTP 503")
    down.retry_after = "60"
    for error in (nzfetch.RateLimited("busy", retry_after="60"), down):
        assert run(["forecast", *point], error=error)[1]["error"]["retry_after"] == "60"
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(support, "CACHE", Path(folder)), \
                mock.patch.object(nzfetch, "fetch_bytes", side_effect=error), contextlib.redirect_stderr(err):
            cli.main(["forecast", *point])
        assert "retry after: 60" in err.getvalue(), err.getvalue()


def check_cache():
    calls = []

    def fake(url, **_):
        calls.append(url)
        return b"{}", "", url

    with tempfile.TemporaryDirectory() as folder, mock.patch.object(support, "CACHE", Path(folder)), \
            mock.patch.object(support.nzfetch, "fetch_bytes", fake):
        first = support.fetch("https://api.met.no/x", "api.met.no", max_age=1800, timeout=10)
        assert support.fetch("https://api.met.no/x", "api.met.no", max_age=1800, timeout=10) == first and len(calls) == 1
        saved = next(Path(folder).glob("*.json"))
        saved.write_text(saved.read_text().replace(first[1], "2026-01-01T00:00:00Z"))
        support.fetch("https://api.met.no/x", "api.met.no", max_age=1800, timeout=10)
        assert len(calls) == 2  # an expired copy is refetched, never served

    # Regression: at 00:15 in the Chathams, today was refused as the future because Auckland was still on yesterday.
    clock = datetime(2026, 12, 22, 10, 30, tzinfo=timezone.utc)
    for spot, day, code in ((["--lat", "-43.95", "--lon", "-176.55"], "2026-12-23", 5), (["--lat", "-41.29", "--lon", "174.77"], "2026-12-23", 2),
                            (["--lat", "-43.95", "--lon", "-176.55"], "2026-12-24", 2)):
        with mock.patch.object(cli, "datetime", mock.Mock(now=clock.astimezone)), contextlib.redirect_stdout(io.StringIO()) as said, \
                mock.patch.object(cli, "fetch", side_effect=support.SkillError(5, "reached the source")):
            assert cli.main(["history", *spot, "--from", "2026-12-20", "--to", day, "--json"]) == code, (spot, day, said.getvalue())

    # Regression: a broken reply was kept, so the next hours of runs failed after the source had recovered.
    point = ["--lat", "-41.29", "--lon", "174.77", "--json"]
    for argv, broken in ((["forecast", *point], b"<html>busy</html>"), (["history", *point, "--from", "2026-12-01", "--to", "2026-12-02"], b'{"cut":')):
        asked = []
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(support, "CACHE", Path(folder)), contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(support.nzfetch, "fetch_bytes", lambda url, **_: (asked.append(url) or broken, "", url)):
            assert [cli.main(argv), cli.main(argv)] == [6, 6] and len(asked) == 2 and not list(Path(folder).glob("*.json")), (argv, asked)

    # Regression: a forecast that was out of date was kept too, so the new one was not fetched.
    asked, now = [], datetime(2026, 12, 24, 2, tzinfo=timezone.utc)
    old = (FIXTURES / "met-forecast.json").read_bytes()
    with tempfile.TemporaryDirectory() as folder, mock.patch.object(support, "CACHE", Path(folder)), contextlib.redirect_stdout(io.StringIO()) as said, \
            mock.patch.object(support.nzfetch, "earlier_wait", lambda: "417"), \
            mock.patch.object(cli, "datetime", mock.Mock(now=lambda _: now)), \
            mock.patch.object(support.nzfetch, "fetch_bytes", lambda url, **_: (asked.append(url) or old, "", url)):
        assert [cli.main(["forecast", *point]), cli.main(["forecast", *point])] == [5, 5] and len(asked) == 2, asked
    assert "stale" in said.getvalue() and said.getvalue().count('"retry_after": "417"') == 2, said.getvalue()


CHECKS = (check_forecast, check_history, check_formulas, check_errors, check_cache)


def check_all():
    for check in CHECKS:
        check()
    return [check.__name__ for check in CHECKS]
