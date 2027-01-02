#!/usr/bin/env python3
"""Offline checks: four real station files, odd rows and files, failures and the repository contract."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch
import zipfile

import cli

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
from contract_test import audit_skill  # noqa: E402

FIXTURES = ROOT / "tests/fixtures"
LANDING = (FIXTURES / "landing.html").read_text(encoding="utf-8")
FILES = {path.name.replace("GREEN_", "GREEN "): path.read_bytes().decode("ascii") for path in sorted(FIXTURES.glob("*.txt"))}
AUCKLAND, NELSON, MANAWATU, GREEN = FILES
ZIP_URL = "https://www.linz.govt.nz/sites/default/files/2026-08/NZ_Tide_Constituents_2025.zip"


def pack(files) -> bytes:
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return body.getvalue()


def call(*args, page=LANDING, body=None, code=0, as_json=True):
    out, err = io.StringIO(), io.StringIO()
    reply = body if isinstance(body, Exception) else (pack(FILES) if body is None else body, "application/zip", ZIP_URL)
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), \
            redirect_stdout(out), redirect_stderr(err):
        got = cli.main([*args, *(["--json"] if as_json else [])])
    assert got == code, (got, out.getvalue(), err.getvalue())
    if not as_json:
        return out.getvalue() + err.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and "status" not in data
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def changed(name, *pairs) -> bytes:
    text = FILES[name]
    for old, new in pairs:
        assert old in text, old
        text = text.replace(old, new)
    return pack({**FILES, name: text})


def check_stations():
    data = call("stations")
    meta, rows = data["meta"], {one["station"]: one for one in data["results"]}
    assert list(rows) == ["AUCKLAND", "GREEN ISLAND", "Manawatu River", "NELSON"] and not meta["partial"]
    assert meta["release"] == "NZ Tide Constituents 2025" and meta["download_url"] == ZIP_URL and meta["latest_data"] == "2025-12-31"
    auckland = rows["AUCKLAND"]
    assert (auckland["station_number"], auckland["latitude"], auckland["longitude"]) == ("070", -36.85, 174.7667)
    assert (auckland["measured_from"], auckland["measured_to"], auckland["reference_date"]) == ("2004-01-01", "2025-12-31", "2014-12-31")
    assert auckland["notes"] == [] and "constituents" not in auckland
    # LINZ's file puts Nelson at 14 degrees 16 minutes. That is not passed on as a position.
    assert rows["NELSON"]["latitude"] is rows["NELSON"]["longitude"] is None and "1416" in rows["NELSON"]["notes"][0]
    assert "354" in rows["GREEN ISLAND"]["notes"][0] and rows["GREEN ISLAND"]["station_number"] == "254"
    assert "station 79, not 148" in rows["Manawatu River"]["notes"][0] and "2019-12-31" in rows["Manawatu River"]["notes"][1]
    assert [one["station"] for one in call("stations", "green")["results"]] == ["GREEN ISLAND"]
    # LINZ names the file 354 and writes 254 inside it. Either number finds the station.
    for number in ("254", "354"):
        assert [one["station"] for one in call("stations", number)["results"]] == ["GREEN ISLAND"]
        assert call("show", number)["results"][0]["station"] == "GREEN ISLAND"
    none = call("stations", "wanaka")
    assert none["results"] == [] and none["meta"]["total"] == 0 and none["meta"]["stations_published"] == 4
    assert "position not usable" in call("stations", as_json=False)


def check_constants():
    data = call("show", "Auckland")
    station = data["results"][0]
    values = {one["constituent"]: one for one in station["constituents"]}
    assert len(values) == station["constituent_count"] == 28
    assert values["M2"] == {"number": 14, "constituent": "M2", "frequency_cycles_per_hour": 0.0805114, "amplitude_cm": 114.1986, "phase_g_degrees": 204.5}
    assert "UTC+12" in data["meta"]["units"]["phase_g_degrees"] and "centimetres" in data["meta"]["units"]["amplitude_cm"]
    # The Manawatu file runs the period and the amplitude together: 0106/1219134.2423.
    river = call("show", "Manawatū River", "--constituent", "z0")
    assert river["results"][0]["constituents"][0]["amplitude_cm"] == 134.2423 and river["meta"]["latest_data"] == "2019-12-31"
    assert call("show", "70")["results"] == call("show", "070")["results"] == [station]
    # A real constituent that this station does not have is an answer. A made-up one is an error.
    part = call("show", "green island", "--constituent", "M2", "--constituent", "J1")["results"][0]
    assert [one["constituent"] for one in part["constituents"]] == ["M2"] and part["not_published_here"] == ["J1"]
    assert "J1: LINZ publishes no value" in call("show", "green", "--constituent", "J1", as_json=False)
    assert "LINZ uses: 2MN6" in call("show", "auckland", "--constituent", "M99", code=2)["error"]["message"]
    everywhere = call("constituent", "j1")
    assert "AUCKLAND" in [one["station"] for one in everywhere["results"]] and "GREEN ISLAND" in everywhere["meta"]["stations_without_it"]
    text = call("constituent", "M2", as_json=False)
    assert "AUCKLAND (070) | 2004-01-01 to 2025-12-31 | M2 114.1986 cm, 204.5°" in text and "standard time" in text


def check_inputs():
    for args in (["show", "Atlantis"], ["show", "999"], ["show", "an"], ["show", "!"], ["show", ""], ["stations", "-"], ["constituent", "nope"], []):
        call(*args, code=2)
    twin = {**FILES, "071X.txt": FILES[AUCKLAND].replace("AUCKLAND", "AUCKLAND WEST").replace(" 070 ", " 071 ").replace("STN    70", "STN    71")}
    assert call("show", "auckland", body=pack(twin))["results"][0]["station_number"] == "070"
    message = call("show", "auck", body=pack(twin), code=2)["error"]["message"]
    assert "AUCKLAND (070), AUCKLAND WEST (071)" in message


def check_odd_records():
    # One bad row: the others are kept, and only that station's answer is partial.
    body = changed(AUCKLAND, ("4.9046  99.40", "******  99.40"))
    data = call("show", "auckland", body=body)
    assert data["meta"]["partial"] and "2 SA" in data["meta"]["warnings"][0] and data["results"][0]["constituent_count"] == 27
    assert not call("show", "nelson", body=body)["meta"]["partial"]
    # A row for another station, a repeated row, an impossible phase and a dropped row are all named.
    assert "another station" in call("show", "auckland", body=changed(AUCKLAND, ("SA      .00011407   070", "SA      .00011407   071")))["meta"]["warnings"][0]
    assert call("show", "auckland", body=changed(AUCKLAND, (" SA ", " Z0 ")))["results"][0]["constituents"][0]["amplitude_cm"] == 194.345
    assert call("show", "auckland", body=changed(AUCKLAND, ("4.9046  99.40", "4.9046 399.40")))["meta"]["partial"]
    line = next(one for one in FILES[AUCKLAND].splitlines(True) if " SA " in one)
    assert "skips row 2" in call("show", "auckland", body=changed(AUCKLAND, (line, "")))["meta"]["warnings"][0]
    # A file that cannot be trusted is left out and named. Asking for it is an error, not "no such station".
    for pair in (("Units in CM", "Units in MM"), (" M2 ", " MX "), ("31/12/25", "31/12/45"), ("STATION", "PLACE"), ("FREQUENCY", "SPEED")):
        body = changed(AUCKLAND, pair)
        data = call("stations", body=body)
        assert data["meta"]["partial"] and len(data["results"]) == 3 and AUCKLAND in data["meta"]["warnings"][0], pair
        assert AUCKLAND in call("show", "Auckland", body=body, code=6)["error"]["message"]
    extra = call("stations", body=pack({**FILES, "folder/readme.pdf": "x"}))
    assert len(extra["results"]) == 4 and "readme.pdf" in extra["meta"]["warnings"][0]
    assert "time zone 0" in call("show", "auckland", body=changed(AUCKLAND, ("TIME ZONE = 180", "TIME ZONE = 0")))["results"][0]["notes"][0]


def check_failures():
    call("stations", body=b"<html>not a zip</html>", code=6)
    call("stations", body=pack({}), code=6)
    whole = pack(FILES)
    call("stations", body=whole[:-200], code=6)
    call("stations", page=LANDING.replace(".zip", ".pdf"), code=6)
    call("stations", page=LANDING.replace("Tide constituents</h1>", "Page not found</h1>"), code=6)
    call("stations", page=LANDING.replace("https://www.linz.govt.nz/sites", "https://example.com/sites"), code=6)
    link = LANDING[LANDING.index('<a href="https://www.linz.govt.nz/sites'):]
    link = link[:link.index("</a>") + 4]
    # Next year's file is chosen beside this year's, and the address is never fixed in the skill.
    newer = call("stations", page=LANDING.replace(link, link + link.replace("2026-08", "2027-08").replace("2025", "2026")))
    assert newer["meta"]["download_url"].endswith("2027-08/NZ_Tide_Constituents_2026.zip") and newer["meta"]["release"].endswith("2026")
    assert "more than one" in call("stations", page=LANDING.replace(link, link + link.replace("2026-08", "2026-09")), code=6)["error"]["message"]
    fetch = cli.nzfetch
    for failure, code in ((fetch.Blocked("blocked"), 4), (fetch.RateLimited("slow down", retry_after="30"), 4), (fetch.FetchError("timed out"), 5),
                          (fetch.WrongPage("answered HTTP 202"), 4), (fetch.WrongPage("another page"), 6)):
        call("stations", page=failure, code=code)
        call("stations", body=failure, code=code)


def check_fixtures():
    check_stations()
    check_constants()
    check_inputs()
    check_odd_records()
    check_failures()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    if report["ok"]:
        check_fixtures()
        report["checks"].append("station file fixtures")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    raise SystemExit(0 if report["ok"] else 1)
