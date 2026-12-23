#!/usr/bin/env python3
"""Deterministic repository contract and regression tests for nz-electricity."""
from __future__ import annotations

import datetime as dt
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402


def test_demand_url_omits_y6_and_defaults_to_nz_date() -> None:
    url = cli.demand_report_url(dt.date(2026, 5, 22), dt.date(2026, 5, 22), "NZ")
    assert "_rsdr=Y6" not in url, url
    assert "DateFrom=20260522" in url and "DateTo=20260522" in url, url

    # On an NZ morning (2026-05-22 08:00 NZST = 2026-05-21 20:00 UTC), default --from/--to must be 2026-05-22.
    fake_now = dt.datetime(2026, 5, 21, 20, 0, tzinfo=dt.timezone.utc)

    class FakeDateTime(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return fake_now.astimezone(tz) if tz is not None else fake_now.replace(tzinfo=None)

    captured: dict[str, str] = {}

    def fake_fetch(u: str):
        captured["url"] = u
        return [], u

    out = io.StringIO()
    args = cli.build_parser().parse_args(["demand", "--json"])
    with mock.patch.object(cli.dt, "datetime", FakeDateTime), \
            mock.patch.object(cli, "fetch_report_csv_rows", side_effect=fake_fetch), \
            redirect_stdout(out):
        cli.cmd_demand(args)
    payload = json.loads(out.getvalue())
    assert payload["from"] == "2026-05-22" and payload["to"] == "2026-05-22", payload
    assert "DateFrom=20260522" in captured["url"], captured


def test_powerco_and_unison_include_all_filtering() -> None:
    powerco_payload = {
        "features": [
            {"attributes": {"planned_outage": 1, "suburb": "Te Aro", "objectid": 1}},
            {"attributes": {"planned_outage": 0, "suburb": "Kelburn", "objectid": 2}},
        ]
    }
    with mock.patch.object(cli, "request_url_json", return_value=powerco_payload):
        current_only = cli.fetch_powerco_outages(include_all=False)
        all_rows = cli.fetch_powerco_outages(include_all=True)
    assert [r["status"] for r in current_only] == ["current"], current_only
    assert sorted(r["status"] for r in all_rows) == ["current", "planned"], all_rows

    unison_payload = [
        {"outageState": "Recent", "outageID": "R1"},
        {"outageState": "Planned", "outageID": "P1"},
        {"outageState": "Current", "outageID": "C1"},
        {"outageState": "Cancelled", "outageID": "X1"},
        {"outageState": "Completed", "outageID": "D1"},
    ]
    with mock.patch.object(cli, "request_url_json", return_value=unison_payload):
        unison_default = cli.fetch_unison_outages(include_all=False)
        unison_all = cli.fetch_unison_outages(include_all=True)
    assert [r["status"] for r in unison_default] == ["current"], unison_default
    assert sorted(r["status"] for r in unison_all) == ["current", "planned", "recent"], unison_all


def test_outages_and_prices_fail_closed_when_all_upstreams_fail() -> None:
    # Outages: all companies fail -> non-zero exit 5.
    out = io.StringIO()
    args = cli.build_parser().parse_args(["outages", "--company", "powerco", "--json"])
    with mock.patch.object(cli, "fetch_company_outages", return_value=([], "Powerco: timeout (timed out)")), \
            redirect_stdout(out):
        try:
            cli.cmd_outages(args)
            raise AssertionError("expected non-zero exit when all outage upstreams fail")
        except SystemExit as exc:
            assert exc.code == 5, exc.code
    payload = json.loads(out.getvalue())
    assert payload["count"] == 0 and len(payload["errors"]) == 1

    # Partial failure (1 company succeeds with 0 active outages, 1 fails) -> still exits 0.
    def partial_fetch(key: str, include_all: bool):
        if key == "powerco":
            return [], "Powerco: timeout"
        return [], None

    out = io.StringIO()
    args_all = cli.build_parser().parse_args(["outages", "--json"])
    with mock.patch.object(cli, "fetch_company_outages", side_effect=partial_fetch), redirect_stdout(out):
        cli.cmd_outages(args_all)
    assert json.loads(out.getvalue())["errors"] == ["Powerco: timeout"]

    # Prices: all upstream CSV fetches fail -> non-zero exit 5.
    err = io.StringIO()
    price_args = cli.build_parser().parse_args(["prices", "--node", "BEN2201", "--from", "2026-05-20", "--to", "2026-05-20", "--json"])
    with mock.patch.object(cli, "try_csv_rows", return_value=([], None, True)), redirect_stderr(err):
        try:
            cli.cmd_prices(price_args)
            raise AssertionError("expected non-zero exit when all price CSVs fail")
        except SystemExit as exc:
            assert exc.code == 5, exc.code


# ---------------------------------------------------------------------------
# Transport-level regression rows (Hawk r2 #444). Every case patches only
# nzfetch.fetch_bytes, so the real request/parse/emit path is exercised.

FAKE_NOW_UTC = dt.datetime(2026, 12, 14, 18, 30, tzinfo=dt.timezone.utc)  # 2026-12-15 07:30 NZDT


class _FakeDateTime(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return FAKE_NOW_UTC.astimezone(tz) if tz is not None else FAKE_NOW_UTC.replace(tzinfo=None)


# The rest of a real EM6 reading, 22 December 2026.
CARBON_REST = {"nz_carbon_t": 56, "nz_carbon_gkwh_prev": 21.6, "nz_carbon_change_gkwh": 0.58, "current_month_avg_gkwh": 21.35, "current_year_avg_gkwh": 42.22,
               "pct_current_year_gkwh": 18.04}


def _run(argv: list[str], route) -> tuple[int, str, str, list[str]]:
    """Run the CLI with a fake transport. route(url) returns bytes or raises."""
    seen: list[str] = []

    def fake_fetch_bytes(url, **_kw):
        seen.append(url)
        return route(url), "text/plain", url

    out, err = io.StringIO(), io.StringIO()
    rc = 0
    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes), \
            mock.patch.object(cli.dt, "datetime", _FakeDateTime), \
            redirect_stdout(out), redirect_stderr(err):
        try:
            rc = cli.main(argv)
        except SystemExit as exc:
            rc = exc.code if isinstance(exc.code, int) else 1
    assert "Traceback" not in err.getvalue(), err.getvalue()
    return rc, out.getvalue(), err.getvalue(), seen


def _fail_503(url):
    raise cli.nzfetch.FetchError(f"HTTP 503 Service Unavailable for {url}")


def _fail_404(url):
    missing = cli.nzfetch.UnexpectedReply(f"HTTP 404 from {url}")
    missing.status = 404
    raise missing


def _demand_csv(*rows: tuple[str, str]) -> bytes:
    lines = ["Demand trends report", "", "Period start,Period end,Region ID,Region,Demand (GWh),Demand ($)"]
    for i, (gwh, dollars) in enumerate(rows):
        lines.append(f"03/11/2026 00:{i * 30 % 60:02d}:00,03/11/2026 00:{(i * 30 + 29) % 60:02d}:59,NZ,New Zealand,{gwh},{dollars}")
    return ("\n".join(lines) + "\n").encode()


def _price_csv(*rows: tuple[str, str, str, str]) -> bytes:
    lines = ["TradingDate,TradingPeriod,PointOfConnection,DollarsPerMegawattHour"]
    lines += [",".join(f'"{c}"' if "," in c else c for c in row) for row in rows]
    return ("\n".join(lines) + "\n").encode()


def _spot_json(price: str) -> bytes:
    return (
        '{"items":[{"timestamp":"2026-12-15T07:30:00","trading_period":16,'
        '"grid_zone_id":1,"grid_zone_name":"Northland","price":' + price + "}]}"
    ).encode()


POWERCO_JSON = json.dumps({
    "features": [
        {"attributes": {"planned_outage": 0, "suburb": "Te Aro", "objectid": 1}},
        {"attributes": {"planned_outage": 1, "suburb": "Kelburn", "objectid": 2}},
    ]
}).encode()

UNISON_JSON = json.dumps([
    {"outageState": "Current", "outageID": "U1"},
    {"outageState": "Recent", "outageID": "U2"},
    {"outageState": "Planned", "outageID": "U3"},
    {"outageState": "Completed", "outageID": "U4"},
]).encode()


def _only(host: str, body: bytes):
    def route(url):
        if host in url:
            return body
        return _fail_503(url)
    return route


def test_non_finite_upstream_values_exit_6() -> None:
    # Failing inputs from the review: each was an uncaught ValueError traceback (exit 1).
    nan_prices = _price_csv(("2026-11-03", "1", "OTA2201", "NaN"), ("2026-11-03", "2", "OTA2201", "99.25"))
    for argv, route in [
        (["prices", "--node", "OTA2201", "--from", "2026-11-03", "--json"], lambda u: nan_prices),
        (["demand", "--json"], lambda u: _demand_csv(("inf", "100"), ("1.5", "200"))),
        (["spot", "--json"], lambda u: _spot_json("1e999")),
        # Nearby: human output, negative infinity, non-finite in a secondary column.
        (["prices", "--node", "OTA2201", "--from", "2026-11-03"], lambda u: _price_csv(("2026-11-03", "1", "OTA2201", "-inf"))),
        (["demand", "--from", "2026-11-03", "--json"], lambda u: _demand_csv(("1.5", "Infinity"))),
        (["spot"], lambda u: _spot_json("-1e999")),
        # Overflowing literal inside an outage feed: every company fails as schema -> 6.
        (["outages", "--company", "unison", "--json"], lambda u: b'[{"outageState":"Current","outageID":"U1","customersOff":1e999}]'),
    ]:
        rc, out, err, _ = _run(argv, route)
        assert rc == 6, (argv, rc, out, err)
        assert "nan" not in out.lower() and "infinity" not in out.lower(), (argv, out)

    # emit backstop: finite inputs whose derived value overflows still fail closed (both modes).
    for argv in (["demand", "--from", "2026-11-03", "--json"], ["demand", "--from", "2026-11-03"]):
        rc, out, err, _ = _run(argv, lambda u: _demand_csv(("1e308", "1"), ("1e308", "1")))
        assert rc == 6 and out == "", (argv, rc, out, err)
        assert "schema failure" in err, err


def test_review_probe_rows_still_pass() -> None:
    # Row 1: demand --from 2026-11-03 drops _rsdr=Y6 and returns both rows.
    rc, out, _, seen = _run(["demand", "--from", "2026-11-03", "--json"], lambda u: _demand_csv(("1.5", "100"), ("1.25", "90")))
    assert rc == 0 and "_rsdr" not in seen[0] and json.loads(out)["count"] == 2, (rc, out, seen)
    # Row 2: no dates at 07:30 NZDT -> NZ date, not UTC date.
    rc, out, _, seen = _run(["demand", "--json"], lambda u: _demand_csv(("1.5", "100")).replace(b"03/11/2026", b"15/12/2026"))
    assert rc == 0 and json.loads(out)["from"] == "2026-12-15" and "DateFrom=20261215" in seen[0], (out, seen)
    # Row 3 / 8: Powerco current-only by default, both with --all.
    rc, out, _, _ = _run(["outages", "--company", "powerco", "--json"], lambda u: POWERCO_JSON)
    assert rc == 0 and [o["status"] for o in json.loads(out)["outages"]] == ["current"], out
    rc, out, _, _ = _run(["outages", "--company", "powerco", "--all", "--json"], lambda u: POWERCO_JSON)
    assert rc == 0 and json.loads(out)["count"] == 2, out
    # Row 4 / 9: Unison --all keeps Recent, drops Completed; default is Current only.
    rc, out, _, _ = _run(["outages", "--company", "unison", "--all", "--json"], lambda u: UNISON_JSON)
    assert rc == 0 and sorted(o["outage_id"] for o in json.loads(out)["outages"]) == ["U1", "U2", "U3"], out
    rc, out, _, _ = _run(["outages", "--company", "unison", "--json"], lambda u: UNISON_JSON)
    assert rc == 0 and [o["outage_id"] for o in json.loads(out)["outages"]] == ["U1"], out
    # Row 5: all nine companies 503 -> exit 5, JSON with errors still printed.
    rc, out, _, _ = _run(["outages", "--json"], _fail_503)
    payload = json.loads(out)
    assert rc == 5 and payload["count"] == 0 and len(payload["errors"]) == 9, (rc, payload)
    # Row 6: every price CSV 404 -> exit 5.
    rc, _, err, _ = _run(["prices", "--node", "OTA2201", "--from", "2026-10-02", "--json"], _fail_503)
    assert rc == 5 and "no EMI energy price file could be read" in err, (rc, err)
    # Row 7: lowercase node, month file.
    prices_csv = _price_csv(("2026-11-03", "1", "OTA2201", "120.5"), ("2026-11-03", "2", "OTA2201", "99.25"),
                            ("2026-11-03", "1", "BEN2201", "50"))
    rc, out, _, _ = _run(["prices", "--node", "ota2201", "--from", "2026-11-03", "--json"], lambda u: prices_csv)
    summary = json.loads(out)["summary"]
    assert rc == 0 and summary["min"] == 99.25 and summary["max"] == 120.5, (rc, out)
    # Row 10: only Powerco up -> exit 0, 1 current outage, 8 errors.
    rc, out, _, _ = _run(["outages", "--json"], _only("powerco", POWERCO_JSON))
    payload = json.loads(out)
    assert rc == 0 and payload["count"] == 1 and len(payload["errors"]) == 8, (rc, payload)
    # Row 11: demand --from/--to --region nz; spot.
    rc, out, _, _ = _run(["demand", "--from", "2026-11-03", "--to", "2026-11-03", "--region", "nz", "--json"],
                         lambda u: _demand_csv(("1.5", "100")))
    assert rc == 0 and json.loads(out)["count"] == 1, out
    rc, out, _, _ = _run(["spot", "--json"], lambda u: _spot_json("123.45"))
    assert rc == 0 and json.loads(out)["prices"][0]["dollars_per_mwh"] == 123.45, out
    # Row 12: all companies Blocked -> exit 4.
    def blocked(url):
        raise cli.nzfetch.Blocked(f"blocked by bot protection at {url}")
    rc, _, _, _ = _run(["outages", "--json"], blocked)
    assert rc == 4, rc
    # Row 13: Unison returns HTML -> exit 6.
    rc, _, _, _ = _run(["outages", "--company", "unison", "--json"], lambda u: b"<html><body>maintenance</body></html>")
    assert rc == 6, rc
    # Row 14: EM6 JSON NaN constant -> exit 6.
    rc, out, _, _ = _run(["spot", "--json"], lambda u: _spot_json("NaN"))
    assert rc == 6 and out == "", (rc, out)


def test_nearby_valid_numeric_inputs() -> None:
    # Thousands separators, negative prices, and human output keep working.
    csv_body = _price_csv(("2026-11-03", "1", "OTA2201", "1,234.5"), ("2026-11-03", "2", "OTA2201", "-0.01"))
    rc, out, _, _ = _run(["prices", "--node", "OTA2201", "--from", "2026-11-03", "--json"], lambda u: csv_body)
    summary = json.loads(out)["summary"]
    assert rc == 0 and summary["max"] == 1234.5 and summary["min"] == -0.01, out
    rc, out, _, _ = _run(["demand", "--from", "2026-11-03"], lambda u: _demand_csv(("1.5", '"1,000"'), ("", "5")))
    assert rc == 0 and out.strip(), (rc, out)
    rc, out, _, _ = _run(["spot"], lambda u: _spot_json("1e2"))
    assert rc == 0 and "Northland" in out, (rc, out)


BLOB_LIST = b"""<?xml version="1.0"?><EnumerationResults><Blobs>
<Blob><Name>Datasets/Retail/%s/20260228_%s</Name></Blob><Blob><Name>Datasets/Retail/%s/20260531_%s</Name></Blob>
</Blobs><NextMarker /></EnumerationResults>"""


def _blob(folder: bytes, name: bytes, body: bytes):
    def route(url):
        if "comp=list" in url:
            return BLOB_LIST % (folder, name, folder, name)
        assert "20260531_" in url, f"did not pick the newest file: {url}"
        return body
    return route


PRICE_HEAD = (
    "MonthEnd,NetworkReportingRegionCode,NetworkReportingRegion,LoadType,FixedDollarPerDayInclGST,VariableDollarPerkWhInclGST,"
    "MonthlyNetworkMeankWh,TotalMonthlyBillDollarsInclGST,NetworkMonthlyChargeDollarsInclGST\n"
)
PRICE_ROWS = (  # trimmed Electricity Authority rows, CC BY 4.0
    "2025-01-31,1,Bay of Islands (Top Energy),Low user,1.1660,0.4385,367,197.19,85.15\n"
    "2026-05-31,39,Invercargill (Electricity Invercargill),Standard user,2.7241,0.2724,850,313.30,109.03\n"
    "2026-05-31,21,Manawat\u016b (Powerco),Low user,1.7434,0.3629,429,208.09,95.00\n"
)
SHARE = (
    "Month ended,Region,Participant code,Entity name,ICP count,ICP share (%)\n"
    "2026-10-31,Dunedin (Aurora Energy),CTCT,Contact Energy,10,100\n"
    "2026-11-30,Dunedin (Aurora Energy),CTCT,Contact Energy,300,75\n"
    "2026-11-30,Dunedin (Aurora Energy),GENE,Genesis Energy,100,25\n"
    "2026-11-30,Queenstown (Aurora Energy),GENE,Genesis Energy,600,100\n"
)


def test_power_prices_and_market_share() -> None:
    prices = _blob(b"RegionalPowerPrices", b"AveragePowerUseAndCosts.csv", (PRICE_HEAD + PRICE_ROWS).encode())
    rc, out, _, _ = _run(["power-prices", "--region", "manawatu", "--user", "low", "--json"], prices)
    payload = json.loads(out)
    assert rc == 0 and [r["average_monthly_bill_nzd"] for r in payload["results"]] == [208.09], out
    assert payload["meta"]["latest_data"] == "2026-05-31" and payload["meta"]["complete"], out
    # Regression: a region with no rows for one kind of user was called complete.
    for argv in (["--region", "manawatu"], ["--region", "manawatu", "--user", "all"], []):
        rc, out, _, _ = _run(["power-prices", *argv, "--json"], prices)
        meta = json.loads(out)["meta"]
        assert rc == 0 and meta["complete"] is False and any("no figures at all" in w and "Manawat\u016b (Powerco), Standard user" in w for w in meta["warnings"]), out
    rc, out, _, _ = _run(["power-prices", "--region", "manawatu", "--user", "standard", "--json"], prices)
    assert rc == 2 and "no standard user figures at all for Manawat" in json.loads(out)["error"]["message"], out
    # Default month only; the January row needs --from.
    rc, out, _, _ = _run(["power-prices", "--json"], prices)
    assert {r["month_end"] for r in json.loads(out)["results"]} == {"2026-05-31"}, out
    rc, out, _, _ = _run(["power-prices", "--region", "Atlantis", "--json"], prices)
    assert rc == 2 and json.loads(out)["results"] == [] and "Invercargill" in json.loads(out)["error"]["message"], out
    rc, out, _, _ = _run(["power-prices", "--from", "2027-01", "--json"], prices)
    assert rc == 2, out
    # Regression: a history that starts before the data, or skips months, was called complete.
    for region, words in (("invercargill", "source starts in 2026-05"), ("bay of islands", "15 of the 16")):
        rc, out, _, _ = _run(["power-prices", "--region", region, "--from", "2020-01" if region == "invercargill" else "2025-02", "--json"], prices)
        assert (rc == 2) if "bay" in region else (words in out and json.loads(out)["meta"]["complete"] is False), (rc, out)
    rc, out, _, _ = _run(["power-prices", "--region", "bay of islands", "--from", "2025-01", "--json"], prices)
    assert "16 of the 17 periods" in out and json.loads(out)["meta"]["complete"] is False, out
    rc, out, _, _ = _run(["power-prices", "--region", "bay of islands", "--from", "2025-01"], prices)
    assert "INCOMPLETE" in out and "raise --limit" not in out, out
    renamed = _blob(b"RegionalPowerPrices", b"AveragePowerUseAndCosts.csv", (PRICE_HEAD + PRICE_ROWS).replace("LoadType", "Load").encode())
    rc, out, _, _ = _run(["power-prices", "--json"], renamed)
    assert rc == 6 and "LoadType" in out, (rc, out)
    short = (PRICE_HEAD + PRICE_ROWS).rstrip()
    rc, out, _, _ = _run(["power-prices", "--json"], _blob(b"RegionalPowerPrices", b"AveragePowerUseAndCosts.csv", short[: short.rindex(",")].encode()))
    assert rc == 6 and "broken row" in out, (rc, out)
    unclosed = short[: short.rindex(",")] + ',"' + short[short.rindex(",") + 1:] + "\n"
    rc, out, _, _ = _run(["power-prices", "--json"], _blob(b"RegionalPowerPrices", b"AveragePowerUseAndCosts.csv", unclosed.encode()))
    assert rc == 6 and "not a readable CSV" in out, (rc, out)
    rc, out, _, _ = _run(["power-prices", "--json"], _fail_503)
    assert rc == 5, (rc, out)

    share = _blob(b"MarketStructure", b"MarketShareTrendsByNetworkReportingRegion.csv", SHARE.encode())
    rc, out, _, _ = _run(["retailers", "--region", "Dunedin", "--json"], share)
    rows = json.loads(out)["results"]
    assert [(r["retailer"], r["connections"], r["share_percent"]) for r in rows] == [("Contact Energy", 300, 75.0), ("Genesis Energy", 100, 25.0)], out
    rc, out, _, _ = _run(["retailers", "--json"], share)
    rows = json.loads(out)["results"]
    assert [(r["region"], r["retailer"], r["share_percent"]) for r in rows] == [("New Zealand", "Genesis Energy", 70.0), ("New Zealand", "Contact Energy", 30.0)], out
    rc, out, _, _ = _run(["retailers", "--region", "Dunedin", "--from", "1999-01", "--json"], share)
    assert "source starts in 2026-10" in out and json.loads(out)["meta"]["complete"] is False, out
    rc, out, _, _ = _run(["retailers", "--region", "Dunedin", "--from", "2026-10", "--json"], share)
    assert json.loads(out)["meta"]["complete"] is True and "INCOMPLETE" not in out, out
    rc, out, _, _ = _run(["retailers", "--limit", "1", "--json"], share)
    meta = json.loads(out)["meta"]
    assert (meta["total"], meta["returned"], meta["complete"]) == (2, 1, False), out


def _survey_book(sections: tuple[str, ...]) -> bytes:
    import zipfile

    main_ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    rows, line = "", 0
    for offset, title in enumerate(sections):
        # 46249 = 15 Aug 2026, 46341 = 15 Nov 2026. The blank B cell checks reading by cell reference.
        for label, old, new in ((title, 46249, 46341), ("Blenhiem", 0, 40.123 + offset), ("Nelson", None, 36.65)):
            line += 1
            rows += f'<row r="{line}"><c r="A{line}" t="inlineStr"><is><t>{label}</t></is></c>'
            rows += "" if old is None else f'<c r="B{line}"><v>{old}</v></c>'
            rows += f'<c r="C{line}"><v>{new}</v></c></row>'
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as book:
        book.writestr("xl/workbook.xml", f'<workbook xmlns="{main_ns}" xmlns:r="{rel_ns}"><sheets><sheet name="RawData" r:id="r1"/></sheets></workbook>')
        book.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="r1" Target="worksheets/sheet1.xml"/></Relationships>')
        book.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{main_ns}"><sheetData>{rows}</sheetData></worksheet>')
    return buffer.getvalue()


def test_advertised_price_survey() -> None:
    titles = ("Retail (c/kWh)", "Lines Component (c/kWh)", "Energy and Other Comp (c/kWh)*")

    def route(url):
        if "15Nov2026" in url:
            raise cli.nzfetch.FetchError(f"HTTP 404 from {url}")
        assert "15Aug2026" in url, url
        return _survey_book(titles)

    argv = ["power-prices", "--source", "advertised", "--from", "2026-01", "--json"]
    rc, out, _, seen = _run([*argv, "--region", "blenheim"], route)
    payload = json.loads(out)
    assert rc == 0 and len(seen) == 2, (out, seen)
    # The source's zero for an unsurveyed quarter is not a price.
    assert [(r["date"], r["retail_cents_per_kwh"]) for r in payload["results"]] == [("2026-11-15", 40.12)], out
    rc, out, _, _ = _run([*argv, "--region", "nelson"], route)
    assert [r["date"] for r in json.loads(out)["results"]] == ["2026-11-15"], out
    rc, out, _, _ = _run(argv, lambda u: _survey_book(titles[:2]))
    assert rc == 6, out
    rc, out, _, seen = _run(argv, lambda u: (_ for _ in ()).throw(cli.nzfetch.FetchError(f"HTTP 404 from {u}")))
    assert rc == 5 and len(seen) == 5, (out, seen)


def test_energy_margin_adds_rpca_margins() -> None:
    def route(url):
        if "by-retailer" in url:
            return b"ReportingPeriodStart,ParticipantShortName,MarginDollarsPerMegawattHour\n2026-07-01,Contact Energy,13.87\n2026-07-01,Genesis Energy,-17.38\n"
        if "by-brand" in url:
            return b"ReportingPeriodStart,CustomerSegment,BrandName,ParticipantShortName,MarginDollarsPerMegawattHour\n2026-07-01,New,Contact,Contact Energy,44.64\n"
        return b"ReportingPeriodStart,NetworkReportingRegion,Margin\n2026-07-01,Dunedin (Aurora Energy),2.33\n"

    with mock.patch.object(cli, "energy_margin_checks", return_value=[]):
        rc, out, _, _ = _run(["energy-margin", "--company", "genesis", "--json"], route)
        data = json.loads(out)
        assert rc == 0 and data["count"] == 0 and data["energy_margins"] == [], out
        extra = data["retail_margins"]
        assert [(r["retailer"], r["margin_nzd_per_mwh"]) for r in extra["by_retailer"]] == [("Genesis Energy", -17.38)], out
        assert extra["status"] == "partial" and "by_region" in extra["errors"][0], out
        rc, out, _, _ = _run(["energy-margin", "--company", "nova", "--json"], lambda u: route("by-brand") if "brand" in u else route(u))
        assert json.loads(out)["retail_margins"]["by_retailer"] == [], out


def test_empty_outage_answer_names_networks_and_claims_nothing() -> None:
    rc, out, _, _ = _run(["outages", "--company", "powerco"], lambda u: b'{"features": []}')
    assert rc == 0 and "Powerco" in out and "does not show that the power is on" in out, out
    rc, out, _, _ = _run(["outages", "--company", "northpower", "--json"], _fail_503)
    assert rc == 7 and "nz-utility-outages" in json.loads(out)["errors"][0], (rc, out)


def test_no_em6_readings_is_a_failure() -> None:
    """Regression: an empty reply gave a count of 0 and exit 0."""
    for command in ("spot", "carbon"):
        for body, code in ((b"", 6), (b"<h1>Down for maintenance</h1>", 6), (b"null", 6), (b"{}", 6), (b'{"items":null}', 6), (b'{"items":["x"]}', 6), (b'{"items":[{}]}', 6), (b'{"items":[]}', 5)):
            rc, out, err, _ = _run([command, "--json"], lambda u: body)
            assert (rc, out) == (code, "") and err, (command, body, rc, out)

    def ask(command: str, *items: dict):
        return _run([*command.split(), "--json"], lambda u: json.dumps({"items": items}).encode())

    # Rows without the number that was asked for are not an answer; zero and negative numbers are.
    zone = {"grid_zone_id": 2, "grid_zone_name": "Auckland"}
    for row in ({"status": "maintenance"}, zone, {**zone, "price": None}, {**zone, "price": "soon"}, {"price": 5}, {"grid_zone_id": "x", "price": 5}):
        assert ask("spot", row)[:2] == (6, ""), row
    for price in (0, -1.5, 12.06):
        rc, out, _, _ = ask("spot", {**zone, "price": price})
        assert rc == 0 and json.loads(out)["prices"][0]["dollars_per_mwh"] == price, out
    south = {"grid_zone_id": 9, "grid_zone_name": "Christchurch", "price": None}
    assert ask("spot", {**zone, "price": 5}, south)[0] == 0 and ask("spot --region 9", {**zone, "price": 5}, south)[0] == 6
    for row in ({"status": "maintenance"}, {"nz_carbon_gkwh": None, "nz_renewable": 99}):
        assert ask("carbon", row, {"nz_carbon_gkwh": 22.3})[:2] == (6, ""), row
    assert ask("carbon", {"nz_carbon_gkwh": 0})[0] == 0


def test_spot_shows_which_prices_are_old_or_missing() -> None:
    """Regression: one time was shown over all rows, though some were hours older, and lost zones went unsaid."""
    names = ["Northland", "Auckland", "Hamilton", "Edgecumbe", "Hawkes Bay", "Taranaki", "Bunnythorpe", "Wellington",
             "Nelson", "Christchurch", "Canterbury", "West Coast", "Otago", "Southland"]
    zones = [{"timestamp": "2026-12-22T07:30:00Z", "trading_period": 42, "grid_zone_id": n, "grid_zone_name": name, "price": 10 + n} for n, name in enumerate(names, 1)]

    def ask(items: list, *extra: str) -> tuple:
        rc, out, _, _ = _run(["spot", *extra], lambda u: json.dumps({"items": items}).encode())
        assert rc == 0, out
        return json.loads(out) if "--json" in extra else out

    whole = ask(zones, "--json")
    assert whole["complete"] is True and whole["warnings"] == [], whole
    assert "WARNING" not in ask(zones) and ask(zones).count("TP42") == 1
    old = [*zones[:1], {**zones[1], "timestamp": "2026-12-22T01:30:00Z", "trading_period": 30}, *zones[2:]]
    text = ask(old)
    assert "Not as recent" in text and "at 2026-12-22T01:30:00Z  TP30" in text and "Timestamp:" not in text, text
    assert "Not as recent" in ask(old, "--region", "auckland") and "WARNING" not in ask(old, "--region", "otago")
    gap = ask([{**zones[0], "price": None}, *zones[1:13]], "--json")
    assert gap["complete"] is False and "Southland" in gap["warnings"][0] and "Northland" in gap["warnings"][1], gap
    # Regression: with no times at all, every price passed as the newest.
    for items in ([{**zone, "timestamp": None} for zone in zones], [{**zones[0], "timestamp": None}, *zones[1:]]):
        data, text = ask(items, "--json"), ask(items)
        assert data["complete"] is False and "no time" in data["warnings"][0] and "Northland" in data["warnings"][0], data
        assert "None" not in text and "WARNING" in text and "time not given" in text, text
    assert "Northland      no price" in ask([{**zones[0], "price": None}, *zones[1:]])


def test_a_frozen_em6_feed_is_not_current() -> None:
    """Regression: readings a day old, all with one time, were given as complete and current."""
    def at(hours: float, zone: str = "Z") -> str:
        return (FAKE_NOW_UTC - dt.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S") + zone

    def ask(command: str, when: str | None) -> tuple:
        price = {"timestamp": when, "trading_period": 1, "grid_zone_id": 2, "grid_zone_name": "Auckland", "price": 5}
        carbon = {"timestamp": when, "trading_period": 1, "nz_carbon_gkwh": 21.5, "nz_renewable": 98.9, "min_24hrs_gkwh": 20.2, "max_24hrs_gkwh": 29.3, **CARBON_REST}
        body = json.dumps({"items": [carbon if command == "carbon" else price]}).encode()
        data, text = (_run([*command.split(), *extra], lambda u: body) for extra in (["--json"], []))
        assert (data[0], text[0]) == (0, 0), (data, text)
        return json.loads(data[1]), text[1]

    for command in ("spot --region auckland", "carbon"):
        for when in (at(0.6), at(1.4), at(0.6, "")):
            data, text = ask(command, when)
            assert data["complete"] is True and data["warnings"] == [] and "WARNING" not in text, (command, when, data)
        for when, words in ((at(24), "24 hours old"), (at(24, ""), "24 hours old"), (at(120), "5 days old"), ("soon", "can't be read"), (at(0.6)[:10], "no time of day"), (None, "no time")):
            data, text = ask(command, when)
            assert data["complete"] is False and words in data["warnings"][0] and "WARNING" in text and words in text, (command, when, data)


def test_carbon_says_which_figures_are_missing() -> None:
    """Regression: a reading with no renewable percentage was complete, and the text said "None%"."""
    when = (FAKE_NOW_UTC - dt.timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    whole = {"timestamp": when, "trading_period": 1, "nz_carbon_gkwh": 21.5, "nz_renewable": 98.9, "min_24hrs_gkwh": 20.2, "max_24hrs_gkwh": 29.3, **CARBON_REST}

    def ask(*items: dict) -> tuple:
        body = json.dumps({"items": items}).encode()
        data, text = (_run(["carbon", *extra], lambda u: body) for extra in (["--json"], []))
        assert (data[0], text[0]) == (0, 0), (data, text)
        return json.loads(data[1]), text[1]

    assert ask(whole, whole)[0]["complete"] is True
    for value in (None, "", "n/a"):
        data, text = ask({**whole, "nz_renewable": value})
        assert data["complete"] is False and "renewable percentage" in data["warnings"][0], data
        assert "Renewable generation: not given" in text and "WARNING" in text and "21.5" in text and "None" not in text, text
    data, text = ask({"timestamp": when, "nz_carbon_gkwh": 21.5})
    assert "24-hour low" in data["warnings"][0] and "None" not in text, (data, text)
    # Regression: a gap in an earlier reading's 24-hour range was returned as complete.
    for key, words in (("nz_renewable", "renewable percentage"), ("min_24hrs_gkwh", "24-hour low"), ("nz_carbon_gkwh", "carbon intensity"), ("nz_carbon_t", "tonnes of carbon"),
                       ("current_year_avg_gkwh", "average this year"), ("trading_period", "trading period")):
        data = ask(whole, {**whole, "timestamp": "2026-12-01T00:00:00Z", key: None}, whole)[0]
        assert data["complete"] is False and data["warnings"] == [f"EM6 gives no figure in the earlier reading at 2026-12-01T00:00:00Z for: {words}"], data


    # Regression: an earlier reading that can't be placed in time was returned as complete.
    for given, words in ((None, "no time"), ("", "no time"), ("soon", "can't be read"), ("2026-12-01", "no time of day")):
        data, text = ask(whole, whole, {**whole, "timestamp": given})
        assert data["complete"] is False and len(data["warnings"]) == 1 and "reading 3 of 3" in data["warnings"][0], (given, data)
        assert words in data["warnings"][0] and words in text, (given, data)
    # Regression: false passed as the figure 0.
    for key, words in (("nz_carbon_gkwh", "carbon intensity"), ("nz_renewable", "renewable percentage")):
        for value in (False, True):
            data = ask(whole, {**whole, key: value})[0]
            assert data["complete"] is False and words in data["warnings"][0], (key, data)
    data, text = ask({**whole, "nz_renewable": False})
    assert data["complete"] is False and "Renewable generation: not given" in text, (data, text)
    # A new field that holds text is not a missing figure; a gap in one that holds numbers is.
    assert ask({**whole, "note": "final"}, {**whole, "note": "final"})[0]["complete"] is True
    assert "extra" in ask({**whole, "extra": 4}, {**whole, "extra": "n/a"})[0]["warnings"][0]
    data = ask({**whole, "current_month_avg_gkwh": None}, whole)[0]
    assert data["complete"] is False and "average this month" in data["warnings"][0], data
    data = ask(whole, {**whole, "something_new": None})[0]
    assert data["complete"] is False and "something_new" in " ".join(data["warnings"]), data


def test_demand_says_which_periods_are_missing() -> None:
    """Regression: periods without a figure were dropped and the total read as the whole day."""
    def ask(body: bytes, *extra: str) -> tuple:
        return _run(["demand", "--from", "2026-11-03", *extra], lambda u: body)[:2]

    head = _demand_csv().decode().split("Demand ($)\n")[0]
    END = "04/11/2026 00:00:00"
    whole = "".join(f"03/11/2026 {n // 2:02d}:{n % 2 * 30:02d}:00,{END},NZ,New Zealand,1.5,100\n" for n in range(48))
    data = json.loads(ask((head + "Demand ($)\n" + whole).encode(), "--json")[1])
    assert data["complete"] is True and data["count"] == 48 and data["summary"]["total_gwh"] == 72, data["warnings"]
    blank = whole.replace(f"12:00:00,{END},NZ,New Zealand,1.5", f"12:00:00,{END},NZ,New Zealand,")
    data = json.loads(ask((head + "Demand ($)\n" + blank).encode(), "--json")[1])
    assert data["complete"] is False and data["count"] == 47 and "2026-11-03T12:00:00" in data["warnings"][0], data["warnings"]
    code, text = ask((head + "Demand ($)\n" + "".join(whole.splitlines(True)[:40])).encode())
    assert code == 0 and "WARNING" in text and "40 of 48" in text, text
    # Regression: a repeated row filled the place of a missing one, and was added to the total.
    lines = whole.splitlines(True)
    data = json.loads(ask((head + "Demand ($)\n" + "".join([*lines[:18], lines[17], *lines[19:]])).encode(), "--json")[1])
    assert data["complete"] is False and data["count"] == 47 and data["summary"]["total_gwh"] == 70.5, data["warnings"]
    assert "repeats 1" in data["warnings"][0] and "47 of 48" in data["warnings"][1], data["warnings"]
    assert ask((head + "Demand ($)\n" + whole + lines[17].replace("1.5", "1.6")).encode(), "--json")[0] == 6
    # Regression: a period from the day before was added to the total and called complete.
    stray = lines[47].replace("03/11/2026", "02/11/2026")
    data = json.loads(ask((head + "Demand ($)\n" + stray + whole).encode(), "--json")[1])
    assert data["complete"] is True and data["count"] == 48 and data["summary"]["total_gwh"] == 72 and "left out here: 2026-11-02" in data["warnings"][0], data["warnings"]
    assert ask((head + "Demand ($)\n" + stray).encode(), "--json") == (6, "")
    # Regression: a mistake in a row for another day made this day incomplete, or refused it.
    for other in (stray, stray.replace("1.5", "1.6"), stray.replace(END, "x")):
        code, text = ask((head + "Demand ($)\n" + stray + other + whole).encode(), "--json")
        data = json.loads(text or "{}")
        assert code == 0 and data["complete"] is True and data["summary"]["total_gwh"] == 72 and len(data["warnings"]) == 1, (code, data.get("warnings"))
    # A report with a broken row is refused, also when that row is for another day.
    for broken in (stray.rpartition(",")[0] + "\n", stray.replace("02/11/2026 23:30:00", "02/11/2026 23:30:xx")):
        assert broken != stray and ask((head + "Demand ($)\n" + broken + whole).encode(), "--json") == (6, "")
    # A line that was cut off is not a period without a figure.
    assert ask((head + "Demand ($)\n" + whole + "04/11/2026 00:00:00,x,NZ").encode(), "--json")[0] == 6
    assert [cli.trading_periods(dt.date(2026, *d)) for d in ((4, 5), (9, 27), (12, 22))] == [50, 46, 48]


def test_demand_labels_of_the_repeated_hour_are_not_clock_times() -> None:
    """Regression: 02:40 and 02:50, EMI's names for the second 02:00 and 02:30, were given as local times."""
    def rows(day: str, times: list[str]) -> str:  # EMI's end is always its start label plus 30 minutes, as in its reports for both days
        first = dt.datetime.strptime(day, "%d/%m/%Y")
        ends = [first + dt.timedelta(hours=int(t[:2]), minutes=int(t[3:]) + 30) for t in times]
        return _demand_csv().decode() + "".join(f"{day} {t}:00,{e:%d/%m/%Y %H:%M:%S},NZ,New Zealand,1.5,100\n" for t, e in zip(times, ends))
    halves = [f"{n // 2:02d}:{n % 2 * 30:02d}" for n in range(48)]
    body = rows("05/04/2026", sorted(halves + ["02:40", "02:50"]))
    data = json.loads(_run(["demand", "--from", "2026-04-05", "--json"], lambda u: body.encode())[1])
    assert data["complete"] is True and data["count"] == 50 and data["summary"]["total_gwh"] == 75, data
    assert [r["period_start"][11:16] for r in data["demand"] if r.get("time_is_label")] == ["02:40", "02:50"], data["demand"][:9]
    assert len(data["warnings"]) == 2 and "not clock times" in data["warnings"][1], data["warnings"]
    ends = lambda d: [(r["period_start"][11:16], r["period_end"][11:16]) for r in d["demand"] if r.get("end_is_label")]
    assert ends(data) == [("02:30", "03:00"), ("02:40", "03:10"), ("02:50", "03:20")], ends(data)
    # Regression: in spring a period ended at 02:00, a time that did not exist, with no warning.
    spring = rows("27/09/2026", [t for t in halves if t[:2] != "02"])
    data = json.loads(_run(["demand", "--from", "2026-09-27", "--json"], lambda u: spring.encode())[1])
    assert data["complete"] is True and ends(data) == [("01:30", "02:00")], ends(data)
    assert len(data["warnings"]) == 1 and "2026-09-27T02:00:00" in data["warnings"][0], data["warnings"]
    normal = json.loads(_run(["demand", "--from", "2026-11-03", "--json"], lambda u: rows("03/11/2026", halves).encode())[1])
    assert normal["warnings"] == [] and not ends(normal), normal["warnings"]
    assert _run(["demand", "--from", "2026-04-05"], lambda u: body.encode())[1].count("EMI label, not a clock time") == 2


def test_demand_times_that_cannot_be_read_are_a_changed_report() -> None:
    """Regression: a blank period start ended in a traceback, and a blank end was given as one of EMI's labels."""
    for day in ("05/04/2026", "03/11/2026"):
        iso = "-".join(reversed(day.split("/")))
        for begin, end in (("", f"{day} 00:30:00"), (f"{day} 00:00:00", ""), ("2026/04/05", f"{day} 00:30:00"), (f"{day} 00:00:00", "soon")):
            body = (_demand_csv().decode() + f"{begin},{end},NZ,New Zealand,1.5,100\n").encode()
            rc, out, err, _ = _run(["demand", "--from", iso, "--json"], lambda u: body)
            assert (rc, out) == (6, "") and "is not a time" in err, (day, begin, end, rc, out, err)


def test_prices_say_what_is_missing() -> None:
    """Regression: half hours without a price were dropped and the average read as the whole day's."""
    def ask(rows: list[tuple[str, str, str, str]], *extra: str) -> tuple:
        return _run(["prices", "--node", "OTA2201", "--from", "2026-11-03", *extra], lambda u: _price_csv(*rows))[:3]

    whole = [("2026-11-03", str(n), "OTA2201", "100") for n in range(1, 49)]
    data = json.loads(ask(whole, "--json")[1])
    assert data["complete"] is True and data["warnings"] == [] and data["count"] == 48, data["warnings"]
    for rows in (whole[:-1], [*whole[:-1], ("2026-11-03", "48", "OTA2201", "")], [*whole[:-1], whole[0]]):
        data = json.loads(ask(rows, "--json")[1])
        assert data["complete"] is False and data["count"] == 47 and "2026-11-03 has 47 of 48" in data["warnings"][0], data["warnings"]
    assert "WARNING: The average" in ask(whole[:-1])[1]
    data = json.loads(ask(whole, "--to", "2026-11-04", "--json")[1])
    assert data["complete"] is False and "2026-11-04 has 0 of 48" in data["warnings"][1] and data["unchecked_dates"] == ["2026-11-04"], data["warnings"]
    data = json.loads(ask([("2026-11-03", "1", "BEN2201", "100")], "--json")[1])
    assert data["complete"] is False and "no prices for OTA2201" in data["warnings"][0], data["warnings"]
    for bad in (("", "1", "OTA2201", "100"), ("soon", "1", "OTA2201", "100"), ("2026-11-03", "", "OTA2201", "100"), ("2026-11-03", "1", "OTA2201", "7"),
                ("2026-11-03", "49", "OTA2201", "100"), ("2026-11-03", "4.5", "OTA2201", "100")):
        rc, out, err = ask([*whole, bad], "--json")
        assert (rc, out) == (6, "") and "schema failure" in err, (bad, rc, out, err)

    def daily(url: str) -> bytes:  # no month file yet, and only the first day's file is out
        if "20261103" not in url:
            _fail_503(url)
        return _price_csv(*whole)
    data = json.loads(_run(["prices", "--node", "OTA2201", "--from", "2026-11-03", "--to", "2026-11-04", "--json"], daily)[1])
    assert data["complete"] is False and (data["missing_dates"], data["unchecked_dates"]) == ([], ["2026-11-03", "2026-11-04"]) and "Try again later: 2026-11-04" in data["warnings"][0], data["warnings"]


def test_clock_changes_without_a_time_zone_database() -> None:
    """Regression: where Python has no time zones, as on Windows, every day had 48 half hours and valid prices were refused."""
    with mock.patch.object(cli.nztime, "NZ", cli.nztime.NewZealandTime()):
        test_demand_labels_of_the_repeated_hour_are_not_clock_times()
        for day, count in (("2026-04-05", 50), ("2026-09-27", 46)):
            rows = [(day, str(n), "OTA2201", "100") for n in range(1, count + 1)]
            data = json.loads(_run(["prices", "--node", "OTA2201", "--from", day, "--json"], lambda u: _price_csv(*rows))[1])
            assert data["complete"] is True and data["count"] == count, data["warnings"]


def test_prices_use_a_day_file_when_the_month_file_lacks_the_day() -> None:
    """Regression: EMI's file for December 2025 lacks the 31st, so a valid node was said to have no prices that day."""
    def day(date: str, node: str = "OTA2201", count: int = 48) -> list[tuple[str, str, str, str]]:
        return [(date, str(n), node, "100") for n in range(1, count + 1)]
    asked = []
    def ask(month: list, daily: list | None, *args: str) -> dict:
        def route(url: str) -> bytes:
            asked.append(url)
            if "ByMonth" in url and url.endswith("_incomplete.csv"):
                return _price_csv(*month)
            if "ByMonth" not in url and "20251231" in url and daily is not None:
                return _price_csv(*daily)
            _fail_404(url)
        return json.loads(_run(["prices", "--node", "OTA2201", *args, "--json"], route)[1])
    both = ("--from", "2025-12-30", "--to", "2025-12-31")
    data = ask(day("2025-12-30"), day("2025-12-31"), "--from", "2025-12-31")
    assert data["complete"] is True and data["count"] == 48, data["warnings"]
    for month in (day("2025-12-30"), day("2025-12-30") + day("2025-12-31", count=20)):
        data = ask(month, day("2025-12-31"), *both)
        assert data["complete"] is True and data["count"] == 96 and len(data["sources"]) == 2, data["warnings"]
    data = ask(day("2025-12-30") + day("2025-12-31", count=20), None, *both)
    assert data["count"] == 68 and data["missing_dates"] == [] and "2025-12-31 has 20 of 48" in data["warnings"][0], data["warnings"]
    data = ask(day("2025-12-30"), None, "--from", "2025-12-31")
    assert data["warnings"] == ["EMI has no price file for: 2025-12-31"], data["warnings"]
    # A complete day for another node still counts as a file read for the date.
    asked.clear()
    data = ask(day("2025-12-30", "BEN2201"), None, "--from", "2025-12-30")
    assert data["missing_dates"] == [] and "no prices for OTA2201" in data["warnings"][0], data["warnings"]
    assert any("20251230" in url for url in asked), asked


def test_prices_try_daily_when_month_covers_only_another_node() -> None:
    date = "2025-12-31"
    other_node = [(date, str(period), "BEN2201", "200") for period in range(1, 49)]
    daily = [(date, str(period), "OTA2201", "100") for period in range(1, 49)]
    for month, average in ((other_node, 100), ([*other_node, (date, "1", "OTA2201", "90")], 99.79)):  # the month's own price wins
        def route(url: str) -> bytes:
            return _price_csv(*(month if "/ByMonth/" in url else daily))

        rc, out, err, seen = _run(["prices", "--node", "OTA2201", "--from", date, "--json"], route)
        assert rc == 0, err
        data = json.loads(out)
        assert (data["complete"], data["count"], data["summary"]["average"]) == (True, 48, average), (data["warnings"], seen)


def test_prices_do_not_blame_the_node_when_the_day_file_cannot_be_read() -> None:
    """Regression: with the day's file down, or answering with a web page, a valid node read as a wrong code."""
    date = "2026-11-03"
    whole = [(date, str(n), "BEN2201", "200") for n in range(1, 49)]
    page = b"<html>Temporarily unavailable</html>"
    def limited(url: str) -> bytes:
        refused = cli.nzfetch.FetchError(f"HTTP 404 from {url}")
        refused.status, refused.asked_to_wait = 404, True
        raise refused
    for down in (_fail_503, limited, lambda url: page, lambda url: b""):
        for month, short in ((whole, False), ([*whole, (date, "1", "OTA2201", "90")], True)):
            data = json.loads(_run(["prices", "--node", "OTA2201", "--from", date, "--json"], lambda url: _price_csv(*month) if "/ByMonth/" in url else down(url))[1])
            assert data["complete"] is False and data["unchecked_dates"] == [date] and len(data["sources"]) == 1, data
            assert "could not be read" in data["warnings"][0] and "Check the point of connection" not in " ".join(data["warnings"]), data["warnings"]
            assert ("1 of 48" in " ".join(data["warnings"])) is short, data["warnings"]
    # A page for one address must not stop the other one being tried.
    data = json.loads(_run(["prices", "--node", "BEN2201", "--from", date, "--json"], lambda url: _price_csv(*whole) if "_incomplete" in url else page)[1])
    assert data["complete"] is False and data["count"] == 48 and "takes priority could not be read" in data["warnings"][0], data["warnings"]
    rc, out, err, _ = _run(["prices", "--node", "BEN2201", "--from", date, "--json"], lambda url: page)
    assert (rc, out) == (5, "") and "try again later" in err, (rc, err)
    rc, out, err, _ = _run(["prices", "--node", "BEN2201", "--from", date, "--json"], _fail_404)
    assert (rc, out) == (5, "") and "no energy price file yet" in err, (rc, err)
    rc, out, err, _ = _run(["prices", "--node", "BEN2201", "--from", date, "--json"], lambda url: _price_csv(*whole).replace(b"PointOfConnection", b"Node"))
    assert (rc, out) == (6, "") and "PointOfConnection" in err, (rc, err)


def test_prices_do_not_blame_the_node_when_a_file_holds_other_dates() -> None:
    """Regression: 2 November's file at 3 November's address counted as read, so a valid node read as a wrong code."""
    def day(date: str) -> list[tuple[str, str, str, str]]:
        return [(date, str(n), "BEN2201", "100") for n in range(1, 49)]
    def ask(month: list | None, final: list, interim: list | None) -> tuple:
        def route(url: str) -> bytes:
            rows = month if "/ByMonth/" in url else interim if url.endswith("_I.csv") else final
            return _price_csv(*rows) if rows else _fail_404(url)
        return _run(["prices", "--node", "BEN2201", "--from", "2026-11-03", "--json"], route)[:3]
    old, wanted = day("2026-11-02"), day("2026-11-03")
    data = json.loads(ask(old, old, None)[1])
    assert data["unchecked_dates"] == ["2026-11-03"] and len(data["sources"]) == 1 and "Check the point of connection" not in " ".join(data["warnings"]), data
    data = json.loads(ask(None, old, wanted)[1])
    assert data["count"] == 48 and data["complete"] is False and len(data["sources"]) == 1, data
    data = json.loads(ask(day("2026-10-03"), wanted, None)[1])  # a month file for the wrong month
    assert data["count"] == 48 and data["complete"] is False and len(data["sources"]) == 1, data
    rc, out, err = ask(None, old, None)
    assert (rc, out) == (6, "") and "only other dates" in err, (rc, out, err)
    # Regression: a file with headings only was reported as a source that did not answer.
    for name in ("20261103_FinalEnergyPrices.csv", "202611_FinalEnergyPrices.csv"):
        rc, out, err, _ = _run(["prices", "--node", "BEN2201", "--from", "2026-11-03", "--json"], lambda url: _price_csv() if url.endswith(name) else _fail_404(url))
        assert (rc, out) == (6, "") and "headings but no rows" in err and name in err, (rc, out, err)
    rc, out, err, _ = _run(["generation", "--month", "2026-11", "--json"], lambda url: b"Trading_Date,Gen_Code,Fuel_Code,Tech_Code,TP1\n")
    assert (rc, out) == (6, "") and "headings but no rows" in err, (rc, out, err)


def test_prices_keep_looking_until_every_period_has_a_price() -> None:
    """Regression: a file with no rows ended the search, and a blank price hid the price in another file."""
    date = "2025-12-31"
    def rows(node: str = "OTA2201", periods=range(1, 49), blank=(), price: str = "100") -> list[tuple[str, str, str, str]]:
        return [(date, str(n), node, "" if n in blank else price) for n in periods]
    def ask(month, final, interim) -> dict:
        def route(url: str) -> bytes:
            body = month if "/ByMonth/" in url else interim if url.endswith("_I.csv") else final
            return body(url) if callable(body) else _price_csv(*body) if body is not None else _fail_404(url)
        rc, out, err, _ = _run(["prices", "--node", "OTA2201", "--from", date, "--json"], route)
        assert rc == 0, err
        return json.loads(out)
    others = rows("BEN2201")
    for files in ((others, [], rows()), (rows(blank=(5,)), rows(), None), (rows(periods=(1, 2)), rows(blank=(1,)), None),
                  (others, rows(blank=(7,)), rows()), (others, others, rows()), ([], [], rows())):
        data = ask(*files)
        # An empty file is not one that was read: EMI may still fill it in.
        assert (data["complete"], data["count"], data["summary"]["average"]) == ([] not in files, 48, 100), (data["warnings"], data["sources"])
    # The month's price wins, then the final daily one, then the interim one: EMI publishes the month file last.
    data = ask(rows(periods=(1,), price="50"), rows(periods=(1, 2), price="70"), rows(price="90"))
    assert [row["dollars_per_mwh"] for row in data["prices"]] == [50, 70] + [90] * 46 and data["complete"] is True, data["warnings"]
    assert data["interim_dates"] == [date], data["interim_dates"]
    # Regression: with no final daily file, the interim price replaced the month's.
    for final in (None, _fail_503):
        data = ask(rows(periods=(1,), price="80"), final, rows(price="40"))
        assert [row["dollars_per_mwh"] for row in data["prices"]] == [80] + [40] * 47, data["prices"][:3]
        assert (data["summary"]["max"], data["summary"]["average"], data["interim_dates"]) == (80, 40.83, [date])
    assert ask(rows(periods=(1,)), rows(), None)["interim_dates"] == []
    # Regression: a month file that could not be read ended in advice to check a valid node code.
    data = ask(_fail_503, others, None)
    assert data["unchecked_dates"] == [date] and "Check the point of connection" not in " ".join(data["warnings"]), data["warnings"]
    assert "Check the point of connection" in " ".join(ask(None, others, None)["warnings"])
    # Regression: prices from a lower file were called complete although the file that takes priority had timed out.
    for files in ((_fail_503, rows(), None), (None, _fail_503, rows()), (rows(periods=(1,)), _fail_503, rows())):
        data = ask(*files)
        assert (data["count"], data["complete"], data["unchecked_dates"]) == (48, False, [date]) and "takes priority could not be read" in data["warnings"][0], data["warnings"]
    for files in ((rows(), _fail_503, _fail_503), (None, rows(), _fail_503), (None, None, rows())):
        assert ask(*files)["warnings"] == [], files
    # Regression: a damaged file ended the command, though another file had every price.
    good = _price_csv(*rows())
    broken = (good[:good.rindex(b",")], good[:-2], good.replace(b"PointOfConnection", b"Node"), good.replace(b"OTA2201", b'"OTA2201', 1),
              # Regression: a bad date or period ended the command, and a bad price was filled from another file without a word.
              good.replace(b"2025-12-31,7,", b"2025-12-3X,7,"), good.replace(b",7,OTA", b",X,OTA"), good.replace(b",7,OTA", b",49,OTA"),
              good.replace(b",7,OTA2201,100", b",7,OTA2201,1X0"), good.replace(b",7,OTA2201,100", b",7,OTA2201,NaN"), good.replace(b",7,OTA", b",6,OTA").replace(b",6,OTA2201,100", b",6,OTA2201,90", 1))
    assert len({*broken, good}) == len(broken) + 1
    for body in broken:
        cut = lambda url: body
        for files in ((cut, rows(), None), (None, cut, rows()), (rows(periods=(1,)), cut, rows())):
            data = ask(*files)
            assert (data["count"], data["summary"]["average"], data["complete"], data["unchecked_dates"]) == (48, 100, False, [date]), data["warnings"]
            assert "takes priority could not be read" in data["warnings"][0], data["warnings"]
        rc, out, err, _ = _run(["prices", "--node", "OTA2201", "--from", date, "--json"], cut)
        assert rc == 6 and not out and "no EMI energy price file could be read" in err, (rc, out, err)
    # Regression: the dates were picked before the file was checked, so a mistake on another day was not noticed.
    for bad in (("2025-12-30", "49", "OTA2201", "100"), ("2025-12-30", "7", "OTA2201", "1X0")):
        for files in ((rows() + [bad], rows(), None), (None, rows() + [bad], rows())):
            data = ask(*files)
            assert (data["count"], data["complete"], data["unchecked_dates"]) == (48, False, [date]), data["warnings"]
    # Regression: a row repeated without its price was called a second, different price, and the file was refused.
    for repeated in (rows() + rows(periods=(1,), blank=(1,)), rows(periods=(1,), blank=(1,)) + rows()):
        for files in ((repeated, None, None), (None, repeated, None)):
            data = ask(*files)
            assert (data["count"], data["summary"]["average"], data["complete"]) == (48, 100, True), data["warnings"]
    # Regression: a month file with the first hours of a day was reported as no file for the day.
    data = ask(rows("BEN2201", periods=(1,)), None, None)
    assert data["missing_dates"] == [] and data["warnings"] == [f"EMI's file covers only part of these days so far, with no prices for OTA2201: {date}"], data["warnings"]
    # Regression: a day whose files timed out was listed with the days EMI has no file for.
    def two_days(url: str, down=_fail_503) -> bytes:
        if url.endswith("_incomplete.csv"):
            return _price_csv(*[("2026-01-01", str(n), "OTA2201", "100") for n in range(1, 49)])
        return down(url) if "/ByMonth/" in url or url.endswith("20260102_FinalEnergyPrices.csv") else _fail_404(url)
    for down, dates in ((_fail_503, ([], ["2026-01-01", "2026-01-02"])), (_fail_404, (["2026-01-02"], []))):
        rc, out, err, _ = _run(["prices", "--node", "OTA2201", "--from", "2026-01-01", "--to", "2026-01-02", "--json"], lambda url: two_days(url, down))
        data = json.loads(out)
        assert (rc, data["missing_dates"], data["unchecked_dates"], data["complete"]) == (0, *dates, False), (err, data["warnings"])
    # Blank everywhere is still a gap, and an empty file is not proof that the node code is wrong.
    data = ask(rows(blank=(5,)), rows(blank=(5,)), rows(blank=(5,)))
    assert data["complete"] is False and "47 of 48" in data["warnings"][0], data["warnings"]
    data = ask(others, [], None)
    assert data["unchecked_dates"] == [date] and "Check the point of connection" not in " ".join(data["warnings"]), data["warnings"]


def test_prices_merge_monthly_and_daily_periods() -> None:
    date = "2025-12-31"
    month = [(date, str(period), "OTA2201", "100") for period in range(1, 48)]
    month += [(date, str(period), "BEN2201", "200") for period in range(1, 49)]
    last_period = (date, "48", "OTA2201", "120")
    for daily, first_price in (([last_period], 100), ([(date, "01", "OTA2201", "110"), last_period], 100)):
        def route(url: str) -> bytes:
            return _price_csv(*(month if "/ByMonth/" in url else daily))

        rc, out, err, _ = _run(["prices", "--node", "OTA2201", "--from", date, "--json"], route)
        assert rc == 0, err
        data = json.loads(out)
        assert data["complete"] is True and data["count"] == 48, data["warnings"]
        assert [row["trading_period"] for row in data["prices"]] == list(range(1, 49)), data["prices"]
        assert [row["dollars_per_mwh"] for row in data["prices"]] == [first_price] + [100] * 46 + [120], data["prices"]


def test_prices_keep_month_rows_when_daily_lacks_the_node() -> None:
    date = "2025-12-31"
    month = [(date, "1", "OTA2201", "90"), (date, "2", "OTA2201", "110")]
    daily = [(date, str(period), "BEN2201", "200") for period in range(1, 49)]

    for daily_body in (_price_csv(*daily), _price_csv()):
        def route(url: str) -> bytes:
            return _price_csv(*month) if "/ByMonth/" in url else daily_body

        rc, out, err, seen = _run(["prices", "--node", "OTA2201", "--from", date, "--json"], route)
        assert rc == 0, err
        data = json.loads(out)
        assert data["count"] == 2 and data["summary"]["average"] == 100, (data["warnings"], seen)
        assert data["missing_dates"] == [] and "2025-12-31 has 2 of 48" in data["warnings"][-1], data["warnings"]
        assert data["unchecked_dates"] == ([] if len(daily_body) > 100 else [date]), "a day file with no rows may still be filled in"


def test_generation_counts_every_plant_of_a_fuel() -> None:
    """Regression: EMI writes geothermal as Geo and GEO and wind as Wind and WIN; one was left out, and --type geothermal and cogen found nothing."""
    head = "Site_Code,POC_Code,Nwk_Code,Gen_Code,Fuel_Code,Tech_Code,Trading_Date," + ",".join(f"TP{n}" for n in range(1, 51))
    plants = [("ohaaki", "Geo", "Geo"), ("te_huka_3", "GEO", "GEO"), ("twf_3", "Wind", "Wind"), ("kaiwera", "WIN", "ONW"), ("whareroa", "Gas", "Cogen"),
              ("huntly", "Gas", "Thrml"), ("rotohiko", "ELE", "BAT"), ("lodestone", "SOL", "PV"), ("lauriston", "Solar", "Solar")]
    def month(first: str, count: int, change=lambda cells: cells) -> bytes:
        lines = [head]
        for offset in range(count):
            day = dt.date.fromisoformat(first) + dt.timedelta(days=offset)
            for name, fuel, tech in plants:
                figures = ["1000"] * cli.trading_periods(day)
                lines.append(",".join(change(["S", "P", "N", name, fuel, tech, day.isoformat(), *figures, *[""] * (50 - len(figures))])))
        return ("\n".join(lines) + "\n").encode()
    def ask(body: bytes, *extra: str, when: str = "2026-11") -> tuple:
        rc, out, err, _ = _run(["generation", "--month", when, *extra], lambda u: body)
        return rc, out, err
    body = month("2026-11-01", 30)
    data = json.loads(ask(body, "--json")[1])
    assert data["complete"] is True and data["warnings"] == [], data["warnings"]
    each = 30 * 48 / 1000
    assert {f["fuel_type"]: f["gwh"] for f in data["fuel_totals"]} == {"Geothermal": 2 * each, "Wind": 2 * each, "Gas": 2 * each, "Solar": 2 * each, "Battery": each}, data["fuel_totals"]
    for kind, count in (("geothermal", 2), ("wind", 2), ("solar", 2), ("cogen", 1), ("co-generation", 1), ("gas", 2), ("battery", 1)):
        data = json.loads(ask(body, "--type", kind, "--json")[1])
        assert data["total_plants"] == count and data["total_gwh"] == round(count * each, 3), (kind, data)
    data = json.loads(ask(body, "--type", "coal", "--json")[1])
    assert data["total_gwh"] is None and data["complete"] is False and "no Coal" in data["warnings"][0], data["warnings"]
    assert "Total: not known" in ask(body, "--type", "coal")[1]
    # Regression: another month's rows were added to the total, or served as the month asked for.
    data = json.loads(ask(month("2026-10-31", 31), "--json")[1])
    assert data["complete"] is True and data["total_gwh"] == round(9 * each, 3) and "left out here: 2026-10-31" in data["warnings"][0], data["warnings"]
    code, out, err = ask(month("2026-10-01", 31), "--json")
    assert (code, out) == (6, "") and "only other dates" in err, (code, out, err)
    # Regression: coal listed on 7 of 30 days was given as complete, since other plants were there every day.
    part = b"\n".join(line for line in body.splitlines() if b",huntly," not in line or b"2026-11-0" in line) + b"\n"
    data = json.loads(ask(part, "--type", "gas", "--json")[1])
    assert data["complete"] is False and "huntly Gas (9 of 30 days)" in data["warnings"][0], data["warnings"]
    assert json.loads(ask(part, "--type", "wind", "--json")[1])["complete"] is True
    # Regression: a plant listed every day under one network, and on some days under a second one too, was called part-month.
    second = body + b"".join(line.replace(b"S,P,N,lodestone", b"S,P,N2,lodestone") + b"\n" for line in body.splitlines() if b",lodestone," in line and b"2026-11-0" in line)
    data = json.loads(ask(second, "--type", "solar", "--json")[1])
    assert data["complete"] is True and data["total_plants"] == 2, data["warnings"]
    # The clock-change months are whole with 50 and 46 half hours on one day.
    for when, count in (("2026-04", 30), ("2026-09", 30)):
        data = json.loads(ask(month(f"{when}-01", count), "--json", when=when)[1])
        assert data["complete"] is True, data["warnings"]
    data = json.loads(ask(month("2026-11-01", 12), "--json")[1])
    assert data["complete"] is False and "12 of the month's 30 days" in data["warnings"][0], data["warnings"]
    blank = month("2026-11-01", 30, lambda c: [*c[:10], "", *c[11:]] if c[3] == "ohaaki" and c[6] == "2026-11-05" else c)
    text = ask(blank)[1]
    assert "WARNING" in text and "ohaaki (1)" in text, text
    rc, out, err = ask(month("2026-11-01", 1, lambda c: [*c[:6], "", *c[7:]]), "--json")
    assert (rc, out) == (6, "") and "schema failure" in err, (rc, out, err)


def test_outage_reply_without_a_list_is_not_zero_outages() -> None:
    """Regression: an ArcGIS error sent with HTTP 200 was reported as no outages."""
    failed = b'{"error":{"code":500,"message":"Error performing query operation","details":[]}}'
    for company in cli.OUTAGE_FETCHERS:
        for body, code in ((failed, 5), (b"{}", 6), (b"null", 6), (b'"soon"', 6)):
            rc, out, _, _ = _run(["outages", "--company", company, "--all", "--json"], lambda u: body)
            assert rc == code and json.loads(out)["errors"], (company, body, rc, out[:300])
        # Only Unison sends a bare list; from anyone else it means the feed has changed.
        assert _run(["outages", "--company", company, "--all", "--json"], lambda u: b"[]")[0] == (0 if company == "unison" else 6), company
    # What each source really sends when it has none.
    none = {"vector": b'{"type":"FeatureCollection","features":[]}', "wellington": b'{"unplannedOutages":[],"plannedOutages":[]}',
            "orion": b'{"CurrentOutages":[],"RecentOutages":[],"PlannedOutages":[]}', "powerco": b'{"features":[]}',
            "aurora": b'{"type":"FeatureCollection","features":[]}', "wel": b'{"type":"x","payload":{"groupedFaults":[],"properties":[]}}',
            "unison": b"[]", "counties": b'{"service_orders":[],"planned_outages":[]}', "top": b'{"no_results":true}'}
    assert set(none) == set(cli.OUTAGE_FETCHERS)
    for company, body in none.items():
        rc, out, _, _ = _run(["outages", "--company", company, "--all", "--json"], lambda u: body)
        assert (rc, json.loads(out)["errors"], json.loads(out)["count"]) == (0, [], 0), (company, rc, out[:300])


def test_an_error_page_that_stalls_is_still_an_error() -> None:
    """Regression: reading the body of an HTTP error could time out, which ended in a traceback."""
    import urllib.error

    class Stalls(io.BytesIO):
        def read(self, *_args):
            raise TimeoutError("The read operation timed out")

    def refuse(*_args, **_kwargs):
        raise urllib.error.HTTPError("https://example.invalid", 503, "x", {}, Stalls())

    key = next(iter(cli.OUTAGE_FETCHERS))
    with mock.patch.dict(cli.OUTAGE_FETCHERS, {key: ("Some network", refuse)}):
        assert cli.fetch_company_outages(key, False) == ([], "Some network: HTTP 503")


def test_rate_limited_outage_feed_exits_4() -> None:
    def limited(url):
        raise cli.nzfetch.RateLimited(f"HTTP 429 from {url}", retry_after="30")

    def busy(url):
        raise cli.nzfetch.RateLimited(f"{url} asked for a pause")

    for route in (limited, busy):
        assert _run(["outages", "--company", "powerco", "--json"], route)[0] == 4


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_demand_url_omits_y6_and_defaults_to_nz_date()
    test_powerco_and_unison_include_all_filtering()
    test_outages_and_prices_fail_closed_when_all_upstreams_fail()
    test_non_finite_upstream_values_exit_6()
    test_review_probe_rows_still_pass()
    test_nearby_valid_numeric_inputs()
    test_power_prices_and_market_share()
    test_advertised_price_survey()
    test_energy_margin_adds_rpca_margins()
    test_empty_outage_answer_names_networks_and_claims_nothing()
    test_no_em6_readings_is_a_failure()
    test_spot_shows_which_prices_are_old_or_missing()
    test_a_frozen_em6_feed_is_not_current()
    test_carbon_says_which_figures_are_missing()
    test_demand_says_which_periods_are_missing()
    test_demand_labels_of_the_repeated_hour_are_not_clock_times()
    test_demand_times_that_cannot_be_read_are_a_changed_report()
    test_prices_say_what_is_missing()
    test_clock_changes_without_a_time_zone_database()
    test_prices_use_a_day_file_when_the_month_file_lacks_the_day()
    test_prices_try_daily_when_month_covers_only_another_node()
    test_prices_do_not_blame_the_node_when_the_day_file_cannot_be_read()
    test_prices_do_not_blame_the_node_when_a_file_holds_other_dates()
    test_prices_keep_looking_until_every_period_has_a_price()
    test_prices_merge_monthly_and_daily_periods()
    test_prices_keep_month_rows_when_daily_lacks_the_node()
    test_generation_counts_every_plant_of_a_fuel()
    test_outage_reply_without_a_list_is_not_zero_outages()
    test_an_error_page_that_stalls_is_still_an_error()
    test_rate_limited_outage_feed_exits_4()
    print("[PASS] nz-electricity prices, market share, margins, demand, NZ date, Powerco/Unison filters, and fail-closed contract tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
