#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import importlib.util
import io
import json
import re
import sys
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
FIXTURES = HERE.parent / "tests" / "fixtures"
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("gwrc_hilltop_contract_cli", HERE / "cli.py")
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)

FIXTURE_NOW = datetime(2026, 12, 22, 1, 25, tzinfo=timezone.utc)  # 13:25 NZST


def server_time(now: datetime, minutes_ago: float = 0) -> str:
    """What a Hilltop server on NZ standard time prints for that moment."""
    return (now + timedelta(hours=12) - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:00")


def series(site, item, units, points, source="Water Level") -> str:
    rows = "".join(f"<E><T>{t}</T><I1>{v}</I1></E>" for t, v in points)
    return (
        f'<Measurement SiteName="{site}"><DataSource Name="{source}"><ItemInfo><ItemName>{item}</ItemName>'
        f"<Units>{units}</Units></ItemInfo></DataSource><Data>{rows}</Data></Measurement>"
    )


def hilltop(*parts) -> str:
    return "<Hilltop>" + "".join(parts) + "</Hilltop>"


def catalogue(item, units, start="2015-01-01T00:00:00", interpolation="Instant", source=None, request_as=None) -> str:
    return (
        f'<HilltopServer><DataSource Name="{source or item}"><Interpolation>{interpolation}</Interpolation>'
        f"<From>{start}</From><To>2026-12-22T12:00:00</To><Measurement Name=\"{item}\">"
        f"<RequestAs>{request_as or item}</RequestAs><Units>{units}</Units></Measurement></DataSource></HilltopServer>"
    )


def run(argv, answer, now=None):
    """Run the CLI with canned responses. `answer` is XML, or a function of the query."""
    calls = []

    def fetch_text(url, **_kwargs):
        query = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        calls.append({**query, "url": url})
        return answer(query) if callable(answer) else answer

    out, err = io.StringIO(), io.StringIO()
    if hasattr(cli, "_SCRUB"):
        cli._SCRUB.clear()
        cli._ERROR_JSON = None
    patches = [mock.patch.object(cli.nzfetch, "fetch_text", fetch_text), mock.patch.object(sys, "argv", ["cli.py", *argv])]
    if now:
        patches.append(mock.patch.object(cli, "utc_now", lambda: now, create=True))
    with contextlib.ExitStack() as stack, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        for patch in patches:
            stack.enter_context(patch)
        try:
            cli.main()
            code = 0
        except SystemExit as exc:
            code = exc.code
    payload = json.loads(out.getvalue()) if out.getvalue().startswith("{") else None
    return code, payload, out.getvalue() + err.getvalue(), calls


# --- regressions: each fails on the version before 2026-12-22 ---------------------


def test_hawkes_bay_returns_named_rivers_from_the_public_file() -> None:
    code, payload, text, calls = run(
        ["rivers", "--council", "hbrc", "--collection", "HBRC_Flow", "--json"], (FIXTURES / "hbrc-river-flow.xml").read_text(encoding="utf-8"), FIXTURE_NOW
    )
    assert code == 0, text
    assert calls[0]["url"].startswith("https://data.hbrc.govt.nz/Envirodata/EMAR.hts?"), calls[0]["url"]
    assert calls[0]["Collection"] == "HBRC_Flow"
    red_bridge = next(r for r in payload["rivers"] if r["site"] == "Tukituki River at Red Bridge")
    assert red_bridge["latest_value"] == 4721.078 and red_bridge["units"] == "l/s"


def test_hawkes_bay_water_meter_file_is_refused() -> None:
    # The server answers any wrong file name with its default file: water meters.
    when = server_time(datetime.now(timezone.utc), 30)
    meters = hilltop(series("000001M1", "Flow", "l/s", [(when, -25.4)]), series("000002L1", "Flow", "l/s", [(when, 45.3)]))
    # --collection is passed so the version before this fix reaches the same answer.
    code, _, text, _ = run(["rivers", "--council", "hbrc", "--collection", "HBRC_Flow", "--json"], meters)
    assert code == 6 and "different data file" in text and "-25.4" not in text, text


def test_times_carry_the_standard_time_offset() -> None:
    raw = server_time(datetime.now(timezone.utc), 30)
    answer = lambda q: catalogue("Flow", "m3/s") if q["Request"] == "MeasurementList" else hilltop(series("Hutt River", "Flow", "m3/s", [(raw, 12.5)]))
    code, payload, text, _ = run(["latest", "--site", "Hutt River", "--measurement", "Flow", "--json"], answer)
    assert code == 0, text
    assert payload["latest_time"] == raw + "+12:00", payload["latest_time"]
    # Read as daylight time, this half-hour-old reading would look 1.5 hours old.
    assert 0.4 <= payload["age_hours"] <= 0.6, payload["age_hours"]
    assert payload["stale"] is False and "standard time" in payload["timezone"]


def test_all_silent_gauges_is_an_error_not_a_total() -> None:
    old = (datetime.now(timezone.utc) - timedelta(days=200)).strftime("%Y-%m-%dT%H:00:00")
    code, payload, text, _ = run(["rainfall", "--json"], hilltop(series("Dead Gauge", "Rainfall", "mm", [(old, 47)])))
    assert code == 5 and "stale" in text and not (payload or {}).get("gauges"), text


# --- time ------------------------------------------------------------------------


def test_offset_supplied_by_the_server_is_kept() -> None:
    for raw in ("2026-07-22T12:00:00+12:00", "2026-07-22T00:00:00Z"):
        when = cli.stamp("gwrc", raw, datetime(2026, 7, 22, 1, tzinfo=timezone.utc))
        assert when["time"] == raw and when["age_hours"] == 1.0 and when["certain"]


def test_west_coast_times_are_not_given_a_guessed_offset() -> None:
    summer = cli.stamp("westcoast", "2026-12-22T13:20:00", FIXTURE_NOW)
    assert summer["time"] == "2026-12-22T13:20:00" and not summer["certain"]
    assert summer["age_hours"] == 1.1, "must report the older of the two possible ages"
    # 14:14 is still to come in standard time, so it can only be daylight time.
    ahead = cli.stamp("westcoast", "2026-12-22T14:14:00", FIXTURE_NOW)
    assert ahead["time"] == "2026-12-22T14:14:00+13:00" and ahead["certain"] and ahead["age_hours"] == 0.2
    winter = cli.stamp("westcoast", "2026-07-22T12:00:00", datetime(2026, 7, 22, 1, tzinfo=timezone.utc))
    assert winter["time"].endswith("+12:00") and winter["certain"]


def test_future_and_modelled_values_never_appear_as_readings() -> None:
    now, later = server_time(FIXTURE_NOW, 15), "2026-12-25T13:00:00"
    answer = hilltop(
        series("Oroua at Awahuri Bridge", "Predicted Flow", "l/s", [(now, 1700), (later, 1656)], "Modeled Flow"),
        series("Oroua at Almadale", "Flow", "l/s", [(now, 1500), (later, 9999)]),
    )
    code, payload, text, calls = run(["rivers", "--council", "horizons", "--json"], answer, FIXTURE_NOW)
    assert code == 0 and [c["Collection"] for c in calls] == ["Flow", "River Level"], text
    assert payload["modelled_series_excluded"] == 2 and payload["future_dated_values_dropped"] == 2
    (row,) = payload["rivers"]
    assert (row["site"], row["latest_value"], row["standard_value"], row["standard_units"]) == ("Oroua at Almadale", 1500.0, 1.5, "m3/s")
    assert row["latest_time"] == now + "+12:00" and row["age_hours"] == 0.2


# --- councils ----------------------------------------------------------------------


def test_every_council_is_usable_and_waikato_is_absent() -> None:
    assert set(cli.COUNCILS) == set(cli.CONFIG) == {
        "gwrc", "hbrc", "marlborough", "northland", "tasman", "horizons", "gisborne", "southland", "westcoast", "taranaki", "nelson",
    }
    now = server_time(FIXTURE_NOW, 5)
    for key, cfg in cli.CONFIG.items():
        assert cfg["licence"] and cfg["region"]
        site = (cfg.get("sentinels") or {}).get("rainfall", ["Gauge at Hall Road"])[0]
        answer = hilltop(series(site, cfg.get("rain", "Rainfall"), "mm", [(now, 4)], "Rainfall"))
        code, payload, text, _ = run(["rainfall", "--council", key, "--json"], answer, FIXTURE_NOW)
        assert code == 0 and payload["gauges"][0]["total_mm"] == 4 and payload["publisher"] == cli.COUNCILS[key][0], (key, text)
    code, _, text, _ = run(["soil", "--council", "nelson"], hilltop())
    assert code == 7 and "soil is not available" in text
    # Tasman's robots.txt disallows everything: nothing new was added for it.
    for argv in (["soil"], ["groundwater"], ["compare", "--site", "S", "--measurement", "Flow"], ["season", "--site", "S", "--from", "2026-12-01"]):
        code, _, text, calls = run([*argv, "--council", "tasman"], hilltop(), FIXTURE_NOW)
        assert code == 7 and not calls, text


def test_units_are_normalised_beside_the_published_value() -> None:
    for units, expected in {"cumecs": (2.0, "m3/s"), "l/s": (0.002, "m3/s"), "m³/sec": (2.0, "m3/s"), "mm": (0.002, "m"), "m3/m3": (200.0, "%"), "ARI": (None, None)}.items():
        got = cli.standard_value(2.0, units)
        assert (got["standard_value"], got["standard_units"]) == expected, units


# --- private data --------------------------------------------------------------------


def test_landowner_names_and_consents_never_leave() -> None:
    now = server_time(FIXTURE_NOW, 5)
    private = "Example/Sample A and B 1 Sample Road GPF999"
    answer = hilltop(series(private, "Static Water Level (masl/RL)", "metres", [(now, 4.5)]), series("Example Farm", "Static Water Level (masl/RL)", "m", [(now, 1)]))
    code, payload, text, _ = run(["groundwater", "--council", "gisborne", "--json"], answer, FIXTURE_NOW)
    assert code == 0 and [r["site"] for r in payload["readings"]] == ["Bore GPF999"] and payload["withheld_sites"] == 1, text
    assert "Example" not in text

    def one_bore(q):
        if q["Request"] == "SiteList":
            return f'<HilltopServer><Site Name="{private}"/></HilltopServer>'
        if q["Request"] == "MeasurementList":
            return catalogue("Water Level", "m")
        assert q["Site"] == private
        return hilltop(series(private, "Water Level", "m", [(now, 4.5)]))

    for name in ("Bore GPF999", private):
        code, payload, text, _ = run(["latest", "--council", "gisborne", "--site", name, "--measurement", "Water Level", "--json"], one_bore, FIXTURE_NOW)
        assert code == 0 and payload["site"] == "Bore GPF999" and payload["latest_value"] == 4.5, text
        assert "Sample" not in text and "Bore%20GPF999" in payload["source_url"], text
    assert cli.public_name("tasman", "GW 9999 - Example") == "GW 9999"
    assert cli.bore_label("marlborough", "9999 Example") == "9999"
    assert cli.bore_label("horizons", "Example Land Co") is None and cli.public_name("horizons", "ATH-2010000001") is None


def test_water_use_records_are_refused() -> None:
    code, _, text, calls = run(["rivers", "--council", "horizons", "--collection", "WaterMatters"], hilltop())
    assert code == 7 and not calls, text
    code, _, text, _ = run(["latest", "--site", "S1", "--measurement", "Pumping Volume"], catalogue("Pumping Volume", "m3"))
    assert code == 7 and "water-use" in text, text
    code, _, text, _ = run(["measurements", "--council", "marlborough", "--site", "9999"], catalogue("Meter Reading", "m3"))
    assert code == 7 and "water-use" in text, text
    code, _, text, calls = run(["latest", "--council", "horizons", "--site", "ATH-2010000001", "--measurement", "Flow"], hilltop())
    assert code == 2 and not calls, text
    assert not cli.PRIVATE_COLLECTION.search("Groundwater-Telemetered")


# --- same dates in other years ----------------------------------------------------------


def rain_history(totals, start="2010-01-01T00:00:00", drop=(), item="Rainfall"):
    """A gauge with `totals[year]` mm on every day; `drop` lists years with a week missing."""

    def answer(q):
        if q["Request"] == "MeasurementList":
            return catalogue(item, "mm", start, "Incremental")
        first, end = date.fromisoformat(q["From"]), date.fromisoformat(q["To"])
        assert (q["Method"], q["Interval"]) == ("Total", "1 day")
        # Like the server: a leading row for the day before, then one stamp per midnight.
        days = [(first, 500.0)] + [(first + timedelta(days=i), totals[first.year]) for i in range(1, (end - first).days + 1)]
        if first.year in drop:
            days = days[:-7]
        return hilltop(series("Gauge", item, "mm", [(f"{d}T00:00:00", v) for d, v in days]))

    return answer


def test_season_total_counts_days_and_states_years() -> None:
    totals = {y: 2.0 for y in range(2016, 2026)} | {2026: 1.0, 2020: 4.0}
    argv = ["season", "--site", "Gauge", "--from", "2026-12-01", "--to", "2026-12-20", "--years", "10", "--json"]
    code, payload, text, _ = run(argv, rain_history(totals, "2018-06-01T00:00:00", drop={2022}), FIXTURE_NOW)
    assert code == 0, text
    assert payload["value"] == 20.0 and payload["days_with_data"] == 20, "the row for the day before must not be counted"
    assert payload["years_requested"] == 10 and payload["years_used"] == 7
    assert [y["year"] for y in payload["other_years"]] == [2025, 2024, 2023, 2021, 2020, 2019, 2018]
    reasons = {x["year"]: x["reason"] for x in payload["years_excluded"]}
    assert reasons[2022] == "only 13 of 20 days recorded" and "record starts" in reasons[2017]
    comparison = payload["comparison"]
    assert comparison["other_years_median"] == 40.0 and comparison["other_years_max"] == 80.0
    assert (comparison["rank_from_lowest"], comparison["rank_out_of"]) == (1, 8) and comparison["percent_of_mean"] == 44


def test_a_total_with_any_day_missing_is_not_complete() -> None:
    def one_day_short(q):
        text = rain_history({y: 2.0 for y in range(2010, 2027)})(q)
        return re.sub(r"<E><T>2026-11-10T00:00:00</T><I1>[^<]*</I1></E>", "", text)

    argv = ["season", "--site", "Gauge", "--from", "2026-11-01", "--to", "2026-12-20", "--json"]
    code, payload, text, _ = run(argv, one_day_short, FIXTURE_NOW)
    assert code == 0 and (payload["value"], payload["days_with_data"], payload["days"]) == (98.0, 49, 50), text
    assert payload["complete"] is False and payload["comparison"], "one day in fifty still allows a comparison, but the total is partial"
    assert {y["complete"] for y in payload["other_years"]} == {True}
    assert "PARTIAL" in run(argv[:-1], one_day_short, FIXTURE_NOW)[2]
    assert run(argv, rain_history({y: 2.0 for y in range(2010, 2027)}), FIXTURE_NOW)[1]["complete"] is True


def test_gauges_that_send_nothing_are_counted() -> None:
    now = server_time(FIXTURE_NOW, 5)
    late = server_time(FIXTURE_NOW + timedelta(days=2))
    code, payload, text, _ = run(["rainfall", "--json"], hilltop(
        series("Wet", "Rainfall", "mm", [(now, 5)]), series("Quiet", "Rainfall", "mm", []), series("Broken", "Rainfall", "mm", [(now, "gap")]),
        series("Ahead", "Rainfall", "mm", [(late, 9)]), series("Quiet", "Stage", "mm", []), series("Wet Backup", "Rainfall", "mm", [])), FIXTURE_NOW)
    assert code == 0 and (payload["total_sites"], payload["gauges_without_a_reading"]) == (1, 3), text
    code, payload, text, _ = run(["rivers", "--json"], hilltop(
        series("Hutt River", "Stage", "mm", [(now, 5)]), series("Dry River", "Flow", "m3/s", [])), FIXTURE_NOW)
    assert code == 0 and (payload["total_sites"], payload["sites_without_a_reading"]) == (1, 1), text


def test_known_bore_with_an_empty_reply_is_counted() -> None:
    now = server_time(FIXTURE_NOW, 5)

    def bores(second):
        def answer(q):
            if q["Request"] == "SiteList":
                return '<HilltopServer><Site Name="Bore One"/><Site Name="Bore Two"/></HilltopServer>'
            return hilltop(series(q["Site"], "Groundwater", "m", [(now, 4.5)])) if q["Site"] == "Bore One" else second
        return run(["groundwater", "--council", "southland", "--json"], answer, FIXTURE_NOW)

    empty = ("<Hilltop/>", "<Hilltop><Agency>Example</Agency></Hilltop>", "<Hilltop><Error>No data for site</Error></Hilltop>", hilltop(series("Bore Two", "Groundwater", "m", [])))
    for reply in empty:
        code, payload, text, _ = bores(reply)
        assert code == 0 and (payload["total_series"], payload["sites_without_a_reading"]) == (1, 1), (reply, text)
    code, _, text, _ = bores("<Hilltop><Notice>New layout</Notice></Hilltop>")
    assert code == 6 and "no measurement block" in text, text


def test_unreadable_newest_rainfall_is_disclosed() -> None:
    old, now = server_time(FIXTURE_NOW, 60), server_time(FIXTURE_NOW, 5)
    shown = now + "+12:00"
    _, payload, text, _ = run(["rainfall", "--json"], hilltop(series("Wet", "Rainfall", "mm", [(old, 5), (now, "gap")]), series("Fine", "Rainfall", "mm", [(old, "gap"), (now, 2)])), FIXTURE_NOW)
    assert [(r["site"], r.get("newer_total_unreadable")) for r in payload["gauges"]] == [("Wet", shown), ("Fine", None)], text


def test_unreadable_newest_reading_is_disclosed() -> None:
    """Regression: a newest value of NaN was dropped without a word, and the reading before it looked current."""
    old, now, later = (server_time(FIXTURE_NOW, minutes) for minutes in (60, 5, -600))
    for command, item, units, key in ((["latest", "--site", "S1", "--measurement", "Flow"], "Flow", "m3/s", None),
                                      (["rivers"], "Flow", "m3/s", "rivers"), (["groundwater"], "Water Level", "m", "readings"),
                                      (["soil"], "Soil Moisture", "%", "readings")):
        for gap, told in ((now, True), (later, False)):
            block = series("R27/1234" if command == ["groundwater"] else "S1", item, units, [(old, 12.5), (gap, "NaN")])
            answer = lambda q: catalogue(item, units) if q["Request"] == "MeasurementList" else hilltop(block)
            for extra in (["--json"], []):
                code, payload, text, _ = run([*command, *extra], answer, FIXTURE_NOW)
                assert code == 0, (command, text)
                if extra:
                    row = payload[key][0] if key else payload
                    assert row["latest_value"] == 12.5 and ("newer_value_unreadable" in row) is told, (command, gap, row)
                else:
                    assert ("could not be read" in text) is told, (command, gap, text)


def test_unreadable_reading_is_disclosed_past_a_fast_clock() -> None:
    """Regression: a later future-dated value, or an entry with no value at all, hid the reading that could not be read."""
    old, now, later = (server_time(FIXTURE_NOW, minutes) for minutes in (60, 5, -120))
    no_value = series("S1", "Flow", "m3/s", [(old, 5), (now, "x")]).replace("<I1>x</I1>", "")
    ahead = series("S1", "Flow", "m3/s", [(old, 5), (now, "NaN"), (later, 9)])
    recovered = series("S1", "Flow", "m3/s", [(old, "NaN"), (now, 5), (later, "NaN")])
    for block, told in ((no_value, now + "+12:00"), (ahead, now + "+12:00"), (recovered, None)):
        answer = lambda q: catalogue("Flow", "m3/s") if q["Request"] == "MeasurementList" else hilltop(block)
        for command in (["latest", "--site", "S1", "--measurement", "Flow"], ["rivers"]):
            code, payload, text, _ = run([*command, "--json"], answer, FIXTURE_NOW)
            row = payload["rivers"][0] if command == ["rivers"] else payload
            assert code == 0 and (row["latest_value"], row.get("newer_value_unreadable")) == (5, told), text


def test_comparison_is_withheld_when_it_would_mislead() -> None:
    totals = {y: 2.0 for y in range(2010, 2027)}
    argv = ["season", "--site", "Gauge", "--from", "2026-12-01", "--to", "2026-12-20", "--json"]
    code, payload, text, _ = run(argv, rain_history(totals, "2024-01-01T00:00:00"), FIXTURE_NOW)
    assert code == 0 and payload["comparison"] is None and "only 2 other years" in payload["comparison_missing_reason"], text
    code, payload, text, _ = run(argv, rain_history(totals, drop={2026}), FIXTURE_NOW)
    assert code == 0 and payload["complete"] is False and payload["comparison"] is None and "latest_data" not in payload, text
    code, _, text, _ = run([*argv[:-2], "2026-12-22"], rain_history(totals), FIXTURE_NOW)
    assert code == 2 and "finished day" in text, text
    code, _, text, _ = run([*argv, "--measurement", "Rainfall 24 Hour"], rain_history(totals, item="Rainfall 24 Hour"), FIXTURE_NOW)
    assert code == 2 and "running total" in text, text

    def outage(q):
        if q.get("From", "").startswith("2023"):
            raise cli.nzfetch.FetchError("HTTP 503")
        return rain_history(totals)(q)

    code, _, text, _ = run(argv, outage, FIXTURE_NOW)
    assert code == 5 and "stopped at 2023" in text, "an outage part-way must not shrink the comparison silently"


def test_compare_averages_one_week() -> None:
    def answer(q):
        if q["Request"] == "MeasurementList":
            return catalogue("Soil Moisture", "%")
        first = date.fromisoformat(q["From"])
        assert q["Method"] == "Average" and (date.fromisoformat(q["To"]) - first).days == 7
        return hilltop(series("Gauge", "Soil Moisture", "%", [(f"{first + timedelta(days=i)}T00:00:00", first.year - 2000) for i in range(8)]))

    code, payload, text, _ = run(["compare", "--site", "Gauge", "--measurement", "Soil Moisture", "--years", "4", "--json"], answer, FIXTURE_NOW)
    assert code == 0, text
    assert (payload["from"], payload["to"]) == ("2026-12-15", "2026-12-21") and payload["value"] == 26
    assert payload["years_used"] == 4 and payload["comparison"]["rank_from_lowest"] == 5 and "percent_of_mean" not in payload["comparison"]
    assert cli.shift_year(date(2024, 2, 29), 1) == date(2023, 2, 28)


# --- bad input and bad answers -----------------------------------------------------------


def test_unknown_names_and_broken_answers_fail() -> None:
    now = server_time(FIXTURE_NOW, 5)
    good = hilltop(series("Hutt River", "Stage", "mm", [(now, 5)]))
    code, payload, text, _ = run(["rivers", "--search", "nowhere", "--json"], good, FIXTURE_NOW)
    assert code == 2 and payload["error"]["type"] == "invalid_input" and payload["results"] == [], text
    for body, expected in (("<html/>", 6), ("not xml", 6), (hilltop(), 5), ("<Hilltop><Error>No collection X in the project.</Error></Hilltop>", 2)):
        code, _, text, _ = run(["rivers"], body, FIXTURE_NOW)
        assert code == expected, (body, code, text)
    code, _, text, _ = run(["compare", "--site", "S", "--measurement", "Nope"], catalogue("Flow", "m3/s"), FIXTURE_NOW)
    assert code == 2 and "no measurement" in text, text


if __name__ == "__main__":
    failed = 0
    wanted = re.compile(sys.argv[1]) if len(sys.argv) > 1 else None
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not wanted or wanted.search(name)):
            try:
                test()
                print(f"[PASS] contract {name[5:].replace('_', ' ')}")
            except Exception as exc:  # noqa: BLE001 - report every failure
                failed += 1
                print(f"[FAIL] contract {name[5:].replace('_', ' ')}: {type(exc).__name__}: {str(exc)[:300]}")
    raise SystemExit(1 if failed else run_contract_test(HERE.parent))
