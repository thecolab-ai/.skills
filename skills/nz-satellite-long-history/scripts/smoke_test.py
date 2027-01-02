#!/usr/bin/env python3
"""Offline decoding and rule checks on captured replies, then one bounded live reading."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import math
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.response
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

import cli
import modis

SKILL_DIR = Path(__file__).resolve().parents[1]
REPLIES = json.loads((SKILL_DIR / "tests/fixtures/modis-replies.json").read_text())["replies"]
PRODUCT = {p.code: p for p in modis.PRODUCTS.values()}
TERRA, AQUA, TERRA_LST, AQUA_LST = (PRODUCT[c] for c in ("MOD13Q1", "MYD13Q1", "MOD11A2", "MYD11A2"))
PADDOCK = (171.75, -43.9)
GOOD = {"NDVI": 5000, "EVI": 3000, "pixel_reliability": 0, "VI_Quality": 2116}
WARM = {"LST_Day_1km": 14688, "LST_Night_1km": 14102, "QC_Day": 0, "QC_Night": 0, "Day_view_time": 159, "Night_view_time": 23,
        "Clear_sky_days": 140, "Clear_sky_nights": 136}
BROKEN = "MODIS Subset Creator failed processing request 'https://modis.example/x.pl?modis_date={}&lat=1'."


def captured(name):
    """A stored reply decoded as the skill does it: {period: rows}."""
    product, reply = PRODUCT[REPLIES[name]["product"]], REPLIES[name]["reply"]
    lon, lat = float(reply["longitude"]), float(reply["latitude"])
    codes = sorted({row["modis_date"] for row in reply["subset"]})
    with patch.object(modis.nzfetch, "fetch_json", return_value=reply):
        layers, _ = modis._subset(product, lon, lat, codes)
    return {code: modis.rows_for(product, code, found, lon) for code, found in layers.items()}


class Service:
    """A stand-in for the NASA service, at the level of HTTP replies."""

    def __init__(self, layers=None, broken=(), empty=(), status=None, wait=None, after=0, skip=()):
        self.layers = layers or (lambda product, code: dict(GOOD, composite_day_of_the_year=int(code[5:]) + 3) if product.days == 16 else WARM)
        self.broken, self.empty, self.status, self.wait, self.after, self.skip = broken, empty, status, wait, after, skip
        self.asked = []

    def listed(self, product):
        first, last = ("A2000049", "A2026321") if product.satellite == "Terra" else ("A2002185", "A2026329")
        start = 1 if product.days == 8 or product.satellite == "Terra" else 9
        codes = [f"A{y}{d:03d}" for y in range(2000, 2027) for d in range(start, 366, product.days)]
        return [c for c in codes if first <= c <= last and c not in self.skip]

    def open(self, request, timeout=None):
        url = urllib.parse.urlparse(request.full_url)
        _, kind = url.path.rsplit("/", 2)[-2:]
        product = PRODUCT[url.path.rsplit("/", 2)[-2]]
        query = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
        if kind == "dates":
            return self.reply({"dates": [{"modis_date": c, "calendar_date": modis.period_start(c).isoformat()} for c in self.listed(product)]}, request)
        codes = [c for c in self.listed(product) if query["startDate"] <= c <= query["endDate"]]
        self.asked.append((product.code, codes))
        if self.status and len(self.asked) > self.after:
            raise urllib.error.HTTPError(request.full_url, self.status, "no", {"Retry-After": self.wait} if self.wait else {}, io.BytesIO(b""))
        bad = [c for c in codes if c in self.broken]
        said = BROKEN.format(bad[0]) if bad else "No data available for time period x" if set(codes) & set(self.empty) else None
        if said:
            raise urllib.error.HTTPError(request.full_url, 400, "bad", {}, io.BytesIO(json.dumps(said).encode()))
        lon, lat = float(query["longitude"]), float(query["latitude"])
        x = modis.EARTH_RADIUS * math.radians(lon) * math.cos(math.radians(lat)) - product.cell_m / 2
        y = modis.EARTH_RADIUS * math.radians(lat) - product.cell_m / 2
        prefix = "250m_16_days_" if product.days == 16 else ""
        return self.reply({"xllcorner": str(x), "yllcorner": str(y), "cellsize": product.cell_m, "nrows": 1, "ncols": 1, "subset": [
            {"modis_date": c, "band": prefix + k, "data": [v]} for c in codes for k, v in self.layers(product, c).items()]}, request)

    @staticmethod
    def reply(body, request):
        return urllib.response.addinfourl(io.BytesIO(json.dumps(body).encode()), {"Content-Type": "application/json"}, request.full_url, 200)


def ask(service, *argv):
    """(exit code, output, errors) of a command against the stand-in."""
    out, err = io.StringIO(), io.StringIO()
    with patch.dict(os.environ), patch.object(modis.nzfetch.urllib.request, "build_opener", lambda *_: service), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        for name in ("FETCH_PROXY", "HTTPS_PROXY", "https_proxy"):
            os.environ.pop(name, None)
        code = cli.main([argv[0], "--lon", "171.7612", "--lat", "-43.9043", *argv[1:]])
    return code, out.getvalue(), err.getvalue()


@patch.object(cli.nztime, "now", new=lambda: datetime(2026, 12, 23, tzinfo=cli.nztime.NZ))
def fixture_checks():
    passed = []

    def check(ok, name):
        if not ok:
            raise AssertionError(name)
        passed.append(name)

    def fails(action, code, name):
        try:
            action()
        except modis.SourceError as exc:
            check(exc.code == code, f"{name} (code {exc.code})")
        else:
            check(False, name)

    # Real replies, captured on 23 December 2026.
    found = captured("paddock_terra")
    first, (cloudy,), (last,) = found["A2026289"][0], found["A2026305"], found["A2026321"]
    check((first["ndvi"], first["evi"], first["quality"]) == (.5401, .3059, "good"), "scale factor and good quality")
    check((first["observed_utc_date"], first["nz_date"]) == ("2026-10-23", "2026-10-24"), "day of year read; Terra's pass is the next day in New Zealand")
    check(cloudy["reason"] == "cloud" and "ndvi" not in cloudy and cloudy["pixels_masked"] == 1, "a cloudy period is refused with its reason")
    check(last["quality"] == "marginal" and last["ndvi"] == .4581, "a marginal reading is kept and named")
    check(captured("lake_taupo_aqua")["A2026185"][0]["reason"] == "water", "a lake value that the source calls marginal is refused as water")
    check(captured("sea_aqua")["A2026185"][0]["reason"] == "no_data", "sea has no greenness")
    check([r["reason"] for r in captured("sea_aqua_temperature")["A2026321"]] == ["no_data"] * 2, "sea has no surface temperature")
    day, night = captured("paddock_aqua_temperature")["A2026337"]
    check((day["surface_temperature_c"], night["surface_temperature_c"]) == (20.61, 8.89), "Kelvin times 0.02 to Celsius")
    check(day["clear_utc_dates"] == ["2026-12-05", "2026-12-06", "2026-12-10"] and day["clear_nz_dates"] == day["clear_utc_dates"], "bit 0 is the first day")
    check(night["clear_utc_dates"] == ["2026-12-06", "2026-12-10"] and night["clear_nz_dates"] == ["2026-12-07", "2026-12-11"], "a night pass after noon UTC is the next day here")
    check((day["average_pass_utc"], day["average_pass_solar_hour"]) == ("04:27", 15.9), "solar time to UTC")
    check((day["quality"], day["stated_error"], night["stated_error"]) == ("other", "2 K or less", "1 K or less"), "stated temperature error")
    rows = captured("paddock_terra_temperature_cloud")["A2026313"]
    check(rows[0]["surface_temperature_c"] == 20.61 and rows[1]["reason"] == "cloud", "a cloudy night does not lose the day")

    # Rules, one bit at a time.
    def green(code="A2026289", product=AQUA, **change):
        return modis.greenness(product, code, {**GOOD, "composite_day_of_the_year": int(code[5:]) + 3, **change}, 171.75)[0]
    for change, reason in (({"NDVI": -3000}, "no_data"), ({"pixel_reliability": -1}, "no_data"), ({"pixel_reliability": 2}, "snow_or_ice"),
                           ({"VI_Quality": 2116 | 1 << 14}, "snow_or_ice"), ({"VI_Quality": 2116 | 1 << 10}, "cloud"), ({"pixel_reliability": 3}, "cloud"), ({"VI_Quality": 2116 | 2}, "cloud"),
                           ({"VI_Quality": 2116 | 3}, "quality_too_low"), ({"VI_Quality": 2048 | 13 << 2}, "quality_too_low"),
                           ({"VI_Quality": 5 << 11}, "water"), ({"NDVI": 10001}, "out_of_range")):
        check(green(**change).get("reason") == reason, f"{change} is refused as {reason}")
    check(green(VI_Quality=2116 | 1 << 15)["flags"] == ["possible_shadow"] and green(VI_Quality=2 << 11)["flags"] == ["not_all_land"], "doubts are flagged")
    check(green(EVI=-3000)["evi"] is None and green(EVI=-3000)["ndvi"] == .5, "a missing EVI is not a number")
    check(green("A2002361", composite_day_of_the_year=3)["nz_date"] == "2003-01-03", "a late December period can be dated in January")
    check(green("A2020353", TERRA, composite_day_of_the_year=366)["nz_date"] == "2021-01-01", "31 December UTC is New Year's Day here")
    odd = green("A2016361", composite_day_of_the_year=12)
    check(odd["nz_date"] is None and odd["flags"] == ["date_unknown"] and odd["ndvi"] == .5, "a day outside the period is not trusted as a date")
    check(green(composite_day_of_the_year=280)["flags"] == ["date_unknown"], "a day before the period is not trusted as a date")
    check(REPLIES["paddock_new_year_aqua"]["reply"]["subset"][-1]["data"] == [3] and captured("paddock_new_year_aqua")["A2002361"][0]["reason"] == "cloud",
          "captured New Year period is cloudy")
    warm = lambda **change: modis.temperature(AQUA_LST, "A2026337", {**WARM, **change}, 171.75)[0]
    check(warm(QC_Day=0b11000001)["reason"] == "quality_too_low" and warm(LST_Day_1km=7000)["reason"] == "out_of_range", "poor temperatures are refused")
    check(warm(LST_Day_1km=0, QC_Day=2)["reason"] == "cloud" and warm(LST_Day_1km=0)["reason"] == "no_data", "a zero is never a temperature")
    check(warm(Day_view_time=255)["average_pass_utc"] is None and warm(Day_view_time=255)["clear_nz_dates"] == [], "no pass time means no New Zealand dates")

    # The reply must be the pixel and the periods asked for.
    def spoiled(change):
        reply = copy.deepcopy(REPLIES["paddock_terra"]["reply"])
        change(reply)
        with patch.object(modis.nzfetch, "fetch_json", return_value=reply):
            return modis._subset(TERRA, *PADDOCK, ["A2026289", "A2026305", "A2026321"])
    fails(lambda: spoiled(lambda r: r.update(xllcorner="13761314.35")), 6, "a pixel that does not hold the point is an error")
    fails(lambda: spoiled(lambda r: r["subset"].pop()), 6, "a missing layer is an error")
    fails(lambda: spoiled(lambda r: r.update(subset=r["subset"][:5])), 6, "a missing period is an error")
    fails(lambda: spoiled(lambda r: r["subset"][0].update(data=["x"])), 6, "a value that is not a number is an error")
    cell = spoiled(lambda r: None)[1]
    check(cell["point_to_nearest_edge_m"] == 0 and cell["area_ha"] == 5.4 and abs(cell["centre_latitude"] + 43.90104) < 2e-5, "the pixel read is described")

    # Requests.
    service = Service()
    code, out, _ = ask(service, "history", "--from", "2024-01-01", "--to", "2026-10-31", "--satellite", "terra", "--json")
    data = json.loads(out)
    check(code == 0 and max(len(codes) for _, codes in service.asked) == 10 and len(data["results"]) == 65 and not data["meta"]["partial"],
          "a long history is asked for ten periods at a time")
    check([r["nz_date"] for r in data["results"]] == sorted((r["nz_date"] for r in data["results"]), reverse=True), "newest first")
    check("edge_note" not in data["meta"]["series"][0], "a point in the middle of its pixel has no edge note")
    check(modis.not_listed(TERRA, ["A2020337", "A2021001", "A2021033"]) == ["A2020353", "A2021017"], "periods the archive lacks are found")
    code, out, _ = ask(Service(skip=("A2026209",)), "history", "--from", "2026-07-01", "--to", "2026-08-31", "--satellite", "terra", "--json")
    check(json.loads(out)["meta"]["checked"][0]["not_in_archive"] == ["2026-07-28"], "a satellite outage is named")

    # Regression: the service answers 400 for its own failure on one period, and loses the nine asked for with it.
    window = ("history", "--from", "2026-06-01", "--to", "2026-10-31", "--satellite", "terra")
    whole = len(json.loads(ask(Service(), *window, "--json")[1])["results"])
    code, out, _ = ask(Service(broken=("A2026209", "A2026241")), *window, "--json")
    data = json.loads(out)
    check(code == 0 and data["meta"]["partial"] and len(data["results"]) == whole - 2 and
          [r["period_start_utc"] for r in data["meta"]["checked"][0]["could_not_read"]] == ["2026-08-29", "2026-07-28"], "unreadable periods are named and their neighbours kept")
    text = ask(Service(broken=("A2026209",)), *window)[1]
    check("COULD NOT READ: 2026-07-28" in text and "PARTIAL" in text, "the text says so too")
    code, out, _ = ask(Service(empty=("A2026209",)), "history", "--from", "2026-08-05", "--to", "2026-08-08", "--satellite", "terra", "--json")
    data = json.loads(out)
    check(code == 0 and not data["meta"]["partial"] and data["results"] == [] and data["meta"]["checked"][0]["refused"][0]["reason"] == "not_held",
          "nothing held is an answer, not an outage")
    everything = Service().listed(TERRA)
    code, out, _ = ask(Service(broken=everything), *window, "--json")
    check(code == 5 and json.loads(out)["results"] == [], "nothing readable is an outage, not an empty answer")

    # A request to slow down stops the run, keeps what was read, and keeps the wait.
    code, out, _ = ask(Service(status=429, wait="417"), *window, "--json")
    check(code == 4 and json.loads(out)["error"]["retry_after"] == "417", "a rate limit before any reading is an error with its wait")
    service = Service(status=429, wait="417", after=2)
    code, out, _ = ask(service, "history", "--from", "2010-01-01", "--to", "2026-10-31", "--satellite", "both", "--json")
    data = json.loads(out)
    lost = [r for c in data["meta"]["checked"] for r in c["could_not_read"]]
    check(code == 0 and data["results"] and data["meta"]["partial"] and {r["retry_after"] for r in lost} == {"417"} and any(not r["requested"] for r in lost)
          and len(service.asked) < 15, "after a rate limit the readings are kept and no more is asked")

    # Latest.
    clouded = lambda product, code: dict(GOOD, composite_day_of_the_year=int(code[5:]) + 3, pixel_reliability=3 if code > "A2026280" else 0)
    code, out, _ = ask(Service(clouded), "latest", "--to", "2026-12-20", "--json")
    data = json.loads(out)
    check([(r["satellite"], r["nz_date"]) for r in data["results"]] == [("Aqua", "2026-09-25"), ("Terra", "2026-10-04")], "latest goes back past cloud, one reading for each satellite")
    check(data["results"][0]["days_before_end_date"] == 86 and len(data["meta"]["checked"][0]["refused"]) == 4, "its age and the refused periods are given")
    code, out, _ = ask(Service(), "latest", "--to", "2026-12-20", "--measure", "temperature", "--json")
    check([(r["satellite"], r["time_of_day"]) for r in json.loads(out)["results"]] == [(s, t) for s in ("Aqua", "Terra") for t in ("day", "night")], "day and night are separate readings")

    # Same weeks in each year.
    byyear = lambda product, code: dict(GOOD, NDVI=int(code[1:5]) + (1000 if product.satellite == "Terra" else 0), composite_day_of_the_year=int(code[5:]) + 3)
    code, out, _ = ask(Service(byyear, broken=("A2010281",)), "same-weeks", "--to", "2026-10-31", "--json")
    aqua, terra = json.loads(out)["results"]
    check(terra["latest_year"]["ndvi"] == .3026 and terra["earlier_years"]["ndvi"] == {"lowest": .3, "lowest_year": 2000, "median": .3013, "highest": .3025, "highest_year": 2025, "years": 26}, "the range leaves out the latest year and keeps the satellites apart")
    status = {y["year"]: (y["status"], y["incomplete"]) for y in aqua["years"]}
    check(status[2001] == ("before_archive", False) and status[2010][1] and not status[2011][1], "years before the archive and incomplete years are marked")
    check(aqua["earlier_years"]["ndvi"]["lowest_year"] == 2002 and 2001 not in aqua["earlier_years"]["years_without_a_reading"], "years before the archive are not called empty")
    code, out, _ = ask(Service(byyear), "same-weeks", "--to", "2027-01-05", "--json")
    check(code == 2, "a future window is refused")
    code, out, _ = ask(Service(), "same-weeks", "--to", "2026-01-05", "--from-year", "2024", "--satellite", "aqua", "--json")
    years = json.loads(out)["results"][0]["years"]
    check([(y["from_date"], y["to_date"]) for y in years][1] == ("2024-12-05", "2025-01-05") and years[1]["readings"], "a window can cross New Year")
    check(cli.same_day(date(2024, 2, 29), 2023) == date(2023, 2, 28) and cli.median([3, 1, 2, 10]) == 2.5, "leap day and median")
    drifted = lambda product, code: dict(WARM, Day_view_time=80 if code > "A2026000" else 100)
    argv = ("same-weeks", "--to", "2026-10-31", "--from-year", "2023", "--measure", "temperature", "--satellite", "terra")
    row = json.loads(ask(Service(drifted), *argv, "--json")[1])["results"][0]
    check(row["latest_year"]["average_pass_solar_hour"] == 8 and row["earlier_years"]["average_pass_solar_hour"]["lowest"] == 10
          and "pass, solar hour 2026: 8.0; earlier years: lowest 10.0" in ask(Service(drifted), *argv)[1], "a drifted pass time stands beside the temperature range")
    text = ask(Service(), "same-weeks", "--to", "2026-10-31", "--from-year", "2024")[1]
    check("earlier years: lowest" in text and "Series ended" in text and "usually covers more than one paddock" in text, "text answer carries the range and the limits")
    text = ask(Service(), "latest", "--to", "2026-12-20", "--measure", "temperature")[1]
    check("not air temperature" in text and "about 100 ha" in text and "pass time alone" in text, "temperature carries its limits")

    for argv in (["latest", "--lon", "-43.9", "--lat", "171.75"], ["latest", "--lon", "171"], ["latest", "--lon", "nan", "--lat", "-43"],
                 ["history", "--lon", "171", "--lat", "-43", "--from", "2026-02-01", "--to", "2026-01-01"], ["latest", "--lon", "171", "--lat", "-43", "--to", "2999-01-01"],
                 ["history", "--lon", "171", "--lat", "-43", "--from", "1999-01-01", "--to", "2001-01-01"],
                 ["same-weeks", "--lon", "171", "--lat", "-43", "--to", "2020-01-01", "--from-year", "2021"]):
        with patch.object(modis.nzfetch.urllib.request, "build_opener", lambda *_: Service()), contextlib.redirect_stderr(io.StringIO()):
            check(cli.main(argv) == 2, "bad input refused: " + " ".join(argv))
    return passed


def main():
    try:
        for name in fixture_checks():
            print(f"[PASS] fixture {name}")
    except AssertionError as exc:
        print(f"[FAIL] fixture {exc}")
        return 1
    command = [sys.executable, str(SKILL_DIR / "scripts/cli.py"), "history", "--lon", "175.6021", "--lat", "-40.3042",
               "--from", "2013-01-05", "--to", "2013-01-05", "--satellite", "terra", "--json"]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=75, check=False)
    except subprocess.TimeoutExpired:
        print("[SKIP] network error: live reading timed out")
        return 0
    payload = json.loads(done.stdout)
    if done.returncode in (4, 5):
        print(f"[SKIP] {payload['error']['message']}")
        return 0
    if payload["meta"].get("partial"):
        print(f"[SKIP] {payload['meta']['warnings'][0]}")
        return 0
    try:
        assert done.returncode == 0, payload
        assert [(r["nz_date"], r["ndvi"], r["evi"]) for r in payload["results"]] == [("2013-01-05", .7763, .5655)], payload["results"]
        print("[PASS] live: 5 January 2013 near Palmerston North read as in NASA's original file")
    except (AssertionError, KeyError) as exc:
        print(f"[FAIL] live reading: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
