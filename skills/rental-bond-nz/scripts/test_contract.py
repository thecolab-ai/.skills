#!/usr/bin/env python3
"""Deterministic repository contract test plus offline checks against trimmed real responses."""
import gzip
import io
import json
import subprocess
import sys
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

import cli  # noqa: E402
from contract_test import run_contract_test  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
# Trimmed real responses. Monthly CSVs captured 2026-12-15; the index page,
# quarterly CSV and market-rent pages captured 2026-12-22.
ASSETS = "https://www.tenancy.govt.nz/assets/Uploads/Tenancy/Rental-bond-data/"
DATA_PAGE = "https://www.tenancy.govt.nz/about-tenancy-services/data-and-statistics/rental-bond-data/"
RENT_PAGE = "https://www.tenancy.govt.nz/rent-bond-and-bills/market-rent/?location="
CAPTURED = {
    DATA_PAGE: "rental-bond-data-page-excerpt.html",
    ASSETS + "detailed-monthly-tla-tenancy-december-2026.csv": "detailed-monthly-tla-tenancy-december-2026-excerpt.csv",
    ASSETS + "detailed-monthly-region-tenancy-december-2026.csv": "detailed-monthly-region-tenancy-december-2026-excerpt.csv",
    ASSETS + "detailed-quarterly-tenancy-q1-2020q3-november-2026.csv": "detailed-quarterly-tenancy-november-2026-excerpt.csv",
    RENT_PAGE + "Auckland+-+Avondale&action_doSearchValues=Find+Rent": "market-rent-auckland-avondale.html",
    # The live site ignores a wrong city and answers for the suburb it knows.
    RENT_PAGE + "Dunedin+-+Avondale&action_doSearchValues=Find+Rent": "market-rent-auckland-avondale.html",
    RENT_PAGE + "Avondale&action_doSearchValues=Find+Rent": "market-rent-multiple-avond.html",
    RENT_PAGE + "Nowhereville&action_doSearchValues=Find+Rent": "market-rent-no-results.html",
}


def http_error(status, body=b"", headers=None):
    """What nzfetch raises for an HTTP error, with the reply still readable from its cause."""
    changed = 400 <= status < 500 and status != 408
    error = (cli.nzfetch.UnexpectedReply if changed else cli.nzfetch.FetchError)(f"HTTP {status} from source")
    error.__cause__ = urllib.error.HTTPError("https://example.invalid", status, "x", headers or {}, io.BytesIO(body))
    return error


def run_cli(argv, overrides=None, error=None):
    """Run the real CLI with only the network replaced. Unknown URLs are 404s."""
    overrides = overrides or {}

    def fake_fetch_bytes(url, **_kw):
        if error:
            raise error
        key = url.split("?m=")[0]
        if isinstance(overrides.get(key), Exception):
            raise overrides[key]
        if key in overrides:
            return overrides[key], "text/plain", url
        if key not in CAPTURED:
            raise cli.nzfetch.FetchError(f"HTTP 404 from {url}")
        return (FIXTURES / CAPTURED[key]).read_bytes(), "text/plain", url

    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", fake_fetch_bytes), redirect_stdout(out), redirect_stderr(err):
        code = cli.main([*argv, "--json"])
    return code, json.loads(out.getvalue())


def quarterly_checks():
    code, data = run_cli(["bonds", "--scope", "quarter", "--area", "Avondale", "--from", "2026-07"])
    assert code == 0, data
    rows = [r for r in data["records"] if r["dwelling_type"] == "ALL" and r["bedrooms"] == "ALL"]
    assert [(r["location_id"], r["location"], r["median_rent"]) for r in rows] == [
        ("133100", "Avondale Central (Auckland)", 615),
        ("327500", "Avondale (Christchurch City)", 590),
    ], rows
    assert data["latest_data"] == "2026-07" and "one-bedroom" in " ".join(data["warnings"]), data
    assert "q1-2020q3-november-2026.csv" in data["source_url"]
    print("[PASS] fixture quarterly suburb search finds the current file and joins SA2 names")

    code, data = run_cli(["bonds", "--scope", "quarter", "--area", "170802"])
    assert code == 0 and data["records"][0]["location"] == "170802" and not data["records"][0]["location_named"]
    code, data = run_cli(["bonds", "--scope", "quarter", "--area", "Atlantis"])
    assert code == 2 and "unknown area" in data["message"], data
    # Regression: "All" also matched every place with "all" in its name, so national and local rows were mixed.
    for scope in ("quarter", "tla"):
        code, data = run_cli(["bonds", "--scope", scope, "--area", "All"])
        assert code == 0 and {r["location"].casefold() for r in data["records"]} == {"all"}, (scope, data)
    assert [cli.match_bond_area("All", name, {}) for name in ("All", "ALL", "Allenton East", "Aro Valley")] == [True, True, False, False]
    assert cli.match_bond_area("Allenton", "Allenton East", {})
    # Regression: a dwelling type counted as a place name, so "House" gave houses all over the country.
    code, data = run_cli(["bonds", "--scope", "quarter", "--area", "House"])
    assert code == 2 and "unknown area" in data["message"], data
    code, data = run_cli(["bonds", "--scope", "quarter", "--from", "2027-01"])
    assert code == 2 and "covers 2026-04 to 2026-09" in data["message"], data
    code, data = run_cli(["bonds", "--scope", "quarter", "--from", "2019-01", "--limit", "1"])
    assert code == 0 and data["truncated"] and any(w.startswith("Partial") for w in data["warnings"]), data
    # Regression: a month inside the newest quarter was refused as outside the file.
    whole = run_cli(["bonds", "--scope", "quarter", "--area", "Avondale", "--from", "2026-07"])[1]
    assert whole["file_covers"] == {"from": "2026-04", "to": "2026-09"} and not any("three months" in w for w in whole["warnings"]), whole
    for first, last in (("2026-09", "2026-09"), ("2026-08", "2026-10"), ("2026-07", "2026-07")):
        code, data = run_cli(["bonds", "--scope", "quarter", "--area", "Avondale", "--from", first, "--to", last])
        assert code == 0 and data["records"] == whole["records"] and any("covers three months" in w for w in data["warnings"]), (first, last, data)
        assert any(w.startswith("Partial") for w in data["warnings"]) == (last == "2026-10"), data
    print("[PASS] fixture unknown codes, unknown areas and periods outside the file are explicit")


def monthly_checks():
    for scope in ("tla", "region"):
        code, data = run_cli(["bonds", "--scope", scope, "--from", "2026-08"])
        rows = [(r["time_frame"], r["location"], r["lodged_bonds"], r["median_rent"]) for r in data["records"]]
        assert code == 0 and rows == [
            ("2026-08", "ALL", 13605, 595),
            ("2026-09", "ALL", 13164, 595),
            ("2026-10", "ALL", 13503, 600),
        ], (scope, rows)
        assert data["records"][-1]["active_bonds"] == 525453 and data["latest_data"] == "2026-10"
    code, data = run_cli(["bonds", "--scope", "tla", "--area", "Taupō", "--from", "2026-10"])
    assert code == 0 and [r["location"] for r in data["records"]] == ["Taupo District"], data
    # Regression: a month with no row for the area was left out without a word.
    name = "detailed-monthly-tla-tenancy-december-2026"
    body = (FIXTURES / f"{name}-excerpt.csv").read_bytes()
    cut = b"".join(line for line in body.splitlines(keepends=True) if not (b"Far North" in line and line.startswith(b'"2026-09')))
    assert cut != body
    for source, first, expected in ((cut, "2026-08", True), (cut, "2026-10", False), (body, "2026-08", False)):
        code, data = run_cli(["bonds", "--scope", "tla", "--area", "Far North", "--from", first], {ASSETS + name + ".csv": source})
        gaps = [w for w in data["warnings"] if w.startswith("INCOMPLETE")]
        assert code == 0 and bool(gaps) == expected, (first, data)
        assert not gaps or "Far North District for 1 of the 3 periods asked for: 2026-09." in gaps[0], gaps
    # Regression: a matching area with no row at all in the period vanished while another match answered.
    code, quarterly_page = run_cli(["bonds", "--scope", "quarter", "--area", "Avondale"])
    body = next(path for path in FIXTURES.glob("detailed-quarterly-*.csv")).read_bytes()
    lines = body.splitlines(keepends=True)
    gone = b"".join(line for line in lines if not line.startswith(b"1/07/2026,327500,"))
    assert gone != body
    code, data = run_cli(["bonds", "--scope", "quarter", "--area", "Avondale", "--from", "2026-07", "--to", "2026-09"], {quarterly_page["source_url"].split("?m=")[0]: gone})
    assert code == 0 and {r["location_id"] for r in data["records"]} == {"133100"}, data
    assert any("for 1 of the 2 matching areas: Avondale (Christchurch City)." in w for w in data["warnings"]), data["warnings"]
    assert data["areas_with_missing_periods"] == {"Avondale (Christchurch City)": "2026-07"}, data
    # Regression: only the first ten were named, and none when no area had a row.
    source = {quarterly_page["source_url"].split("?m=")[0]: b"".join(line for line in lines if not line.startswith((b"1/07/2026,327500,", b"1/07/2026,133100,")))}
    code, data = run_cli(["bonds", "--scope", "quarter", "--area", "Avondale", "--from", "2026-07"], source)
    assert code == 0 and data["records"] == [] and any("Avondale (Christchurch City)" in w and "Avondale Central (Auckland)" in w for w in data["warnings"]), data
    older = next(line for line in lines if line.startswith(b"1/07/2026,133100,")).replace(b"1/07/2026", b"1/04/2026", 1)
    source = {quarterly_page["source_url"].split("?m=")[0]: body + b"".join(older.replace(b"133100", str(n).encode()) for n in range(990001, 990016))}
    with patch.object(cli, "match_bond_area", lambda area, location, row: location.startswith("9900") or "Avondale" in location):
        code, data = run_cli(["bonds", "--scope", "quarter", "--area", "Avondale", "--from", "2026-07"], source)
    named = " ".join(w for w in data["warnings"] if w.startswith("INCOMPLETE"))
    assert code == 0 and all(str(n) in named for n in range(990001, 990016)) and len(data["areas_with_missing_periods"]) == 15, data
    assert cli.month_ranges([24314, 24317, 24323], 3) == "2026-03 to 2026-06, 2026-12"
    print("[PASS] fixture monthly TLA and region bond CSVs (real excerpts), with missing months named")


def file_discovery_checks():
    page = (FIXTURES / CAPTURED[DATA_PAGE]).read_text(encoding="utf-8")
    newer = page.replace("tla-tenancy-december-2026", "tla-tenancy-january-2027").replace("to October 2026", "to November 2026")
    monthly = (FIXTURES / "detailed-monthly-tla-tenancy-december-2026-excerpt.csv").read_bytes()
    both = {
        DATA_PAGE: (page + newer).encode(),
        ASSETS + "detailed-monthly-tla-tenancy-january-2027.csv": monthly,
    }
    code, data = run_cli(["bonds", "--limit", "1"], both)
    assert code == 0 and "january-2027" in data["source_url"], data
    assert any("runs to 2026-11" in w for w in data["warnings"]), data["warnings"]
    with patch.object(cli, "STALE_AFTER_MONTHS", -1000):
        assert any(w.startswith("Stale") for w in run_cli(["bonds", "--limit", "1"])[1]["warnings"])
    code, data = run_cli(["bonds"], {DATA_PAGE: b"<html>redesigned</html>"})
    assert code == 6 and data["error"] == "schema_failure", data
    renamed = monthly.replace(b'"Median Rent"', b'"Typical Rent"')
    code, data = run_cli(["bonds"], {ASSETS + "detailed-monthly-tla-tenancy-december-2026.csv": renamed})
    assert code == 6 and "Median Rent" in data["message"], data
    print("[PASS] fixture newest file is chosen; stale, missing and changed files are reported")


def cut_off_checks():
    """Regression: a file that stopped part-way through its last row was read as if the row's figures were blank."""
    name = "detailed-monthly-tla-tenancy-december-2026.csv"
    whole = (FIXTURES / "detailed-monthly-tla-tenancy-december-2026-excerpt.csv").read_bytes().rstrip()
    code, data = run_cli(["bonds"], {ASSETS + name: whole[: whole.rindex(b",")]})
    assert code == 6, data
    # Regression: a quote that is never closed took the rows after it into one cell, and they were not missed.
    lines = whole.split(b"\n")
    first = lines[1].rstrip(b"\r").rsplit(b",", 1)
    quoted = b"\n".join([lines[0], first[0] + b',"' + first[1], *lines[2:]]) + b"\n"
    code, data = run_cli(["bonds"], {ASSETS + name: quoted})
    assert code == 6 and "not a readable CSV" in data["message"], data


def market_rent_checks():
    code, data = run_cli(["market-rent", "--city", "Auckland", "--suburb", "Avondale", "--property-type", "house"])
    assert code == 0, data
    assert [r["median_rent"] for r in data["records"]] == [620, 580, 650, 770, 850], data["records"]
    assert {r["property_type"] for r in data["records"]} == {"House"}
    assert data["finder"]["period"] == "2026-05" and data["all_dwellings"]["median_rent"] == 600
    assert any("one-bedroom" in w for w in data["warnings"])
    print("[PASS] fixture market rent is read from the public results page")

    for argv, text in (
        (["--area", "Dunedin - Avondale"], "answered with 'Auckland - Avondale'"),
        (["--area", "Avondale"], "Christchurch - Avondale"),
        (["--area", "Nowhereville"], "no market-rent results"),
        (["--area", "Auckland - Avondale", "--period", "2025-10"], "01 May 2026 - 31 Oct 2026"),
        (["--area", "Auckland - Avondale", "--property-type", "castle"], "unknown property type"),
    ):
        code, data = run_cli(["market-rent", *argv])
        assert code == 2 and data["error"] == "invalid_input" and text in data["message"], (argv, data)
    code, data = run_cli(["market-rent", "--area", "Auckland - Avondale", "--bedrooms", "9"])
    assert code == 0 and data["records"] == [] and "no figure for that combination" in data["warnings"][0], data
    # The source's "5+ bedrooms" row is not a figure for exactly five, nor for six or more.
    for asked in ("5", "6", "6+"):
        code, data = run_cli(["market-rent", "--area", "Auckland - Avondale", "--property-type", "house", "--bedrooms", asked])
        text = " ".join(data["warnings"])
        assert code == 0 and data["records"] == [] and "House 5+ bedrooms" in text and "--bedrooms 5+" in text, (asked, data)
    code, data = run_cli(["market-rent", "--area", "Auckland - Avondale", "--property-type", "house", "--bedrooms", "5+"])
    assert [r["median_rent"] for r in data["records"]] == [850] and data["warnings"] == [], data
    code, data = run_cli(["market-rent", "--area", "Auckland - Avondale", "--property-type", "house", "--bedrooms", "4+"])
    assert [r["median_rent"] for r in data["records"]] == [770, 850] and data["warnings"] == [], data
    code, data = run_cli(["areas", "--query", "Avondale"])
    assert code == 0 and [a["value"] for a in data["areas"]] == ["Auckland - Avondale", "Christchurch - Avondale"], data
    print("[PASS] fixture wrong city, ambiguous, unknown and unpublished market-rent requests are explicit")


def outage_checks():
    import smoke_test

    code, data = run_cli(["bonds"], error=cli.nzfetch.Blocked("HTTP 403 by Incapsula"))
    assert code == 4 and data["error"] == "blocked" and "Incapsula" in data["message"], data
    process = subprocess.CompletedProcess([], code, stdout=json.dumps(data), stderr="")
    assert "HTTP 403 by Incapsula" in smoke_test.skip_reason(process)
    for status, expected in ((503, 5), (500, 5), (408, 5), (404, 6), (410, 6), (400, 6)):
        code, data = run_cli(["market-rent", "--area", "Auckland - Karori"], error=http_error(status))
        assert code == expected and f"HTTP {status}" in data["message"], data
        process = subprocess.CompletedProcess([], code, stdout=json.dumps(data), stderr="")
        assert bool(smoke_test.skip_reason(process)) is (expected == 5), status
    assert run_cli(["bonds"], error=cli.nzfetch.FetchError("timed out"))[0] == 5
    print("[PASS] fixture blocks and outages keep the real error, and smoke skips repeat it")


def smoke_label_checks():
    """The shared runner must count live lookups, and must not count skips."""
    import smoke_test

    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import run_smoke_tests

    def lines(reply):
        """Labels printed when every CLI call gives this (exit code, output)."""
        out = io.StringIO()
        with patch.object(smoke_test, "run", lambda args, timeout=0: subprocess.CompletedProcess(args, *reply(args), "")), redirect_stdout(out):
            code = smoke_test.main()
        return code, out.getvalue().splitlines()

    def good(args):
        rent = {"kind": "tenancy_market_rent", "records": [{"median_rent": 680}]}
        quarter = {"scope": "quarter", "returned": 3, "records": [{"time_frame": "2026-07", "location": "Avondale"}] * 3}
        return 0, "market-rent" if args == ["--help"] else json.dumps({
            "datasets": {"kind": "tenancy_bond_datasets", "tenancy_asset_datasets": [1, 2, 3], "complete": True, "ckan_count": 0, "ckan_error": None},
            "areas": {"kind": "tenancy_market_rent_areas", "areas": [1] * 5},
            "bonds": quarter if "quarter" in args else {"kind": "tenancy_bond_series", "records": [1] * 6},
            "market-rent": rent}[args[0]])

    def blocked(args):
        return good(args) if args == ["--help"] else (4, json.dumps({"error": "blocked", "message": "HTTP 403"}))

    kinds = lambda rows: [kind for row in rows if (kind := run_smoke_tests.assertion_kind(row))]  # noqa: E731
    code, rows = lines(good)
    assert code == 0 and kinds(rows).count("live") == 5, rows
    code, rows = lines(blocked)
    assert code == 0 and "live" not in kinds(rows) and sum(bool(run_smoke_tests.SKIP_LINE.search(r)) for r in rows) == 5, rows
    assert not any("PASS" in r for r in rows if "live" in r) and "All smoke tests passed" not in rows, rows
    code, rows = lines(lambda args: good(args) if args == ["--help"] else (0, "{}"))
    assert code == 1 and sum(run_smoke_tests.failure_kind(r) == "live" for r in rows) == 5, rows
    for error, expected in (("blocked", 0), ("schema_failure", 1)):
        partial = {"kind": "tenancy_bond_datasets", "tenancy_asset_datasets": [1, 2, 3], "complete": False, "ckan_count": None,
                   "ckan_error": {"error": error, "message": "HTTP 403" if error == "blocked" else "no results list"}}
        code, rows = lines(lambda args: (0, json.dumps(partial)) if args[0] == "datasets" else good(args))
        assert code == expected and kinds(rows).count("live") == 4 and not any("PASS" in r and "CKAN" in r for r in rows), rows
    print("[PASS] fixture smoke labels count live lookups and never count a skip as a pass")


def ckan_reply_checks():
    """Regression: a changed or rejected data.govt.nz reply was called an outage, so the smoke test skipped it."""
    import smoke_test

    ckan = cli.CKAN_ACTION + "package_search?q=rental+bond+data&rows=5"
    rejected = lambda kind: json.dumps({"success": False, "error": {"__type": kind, "message": "x"}}).encode()  # noqa: E731
    changed, outage = "schema_failure", "upstream_unavailable"
    cases = [
        *((json.dumps(reply).encode(), changed) for reply in (
            {"version": 4, "items": []}, {}, [], None, "ok", {"success": None}, {"success": 1, "result": {"results": []}},
            {"success": "true", "result": {"results": []}}, {"result": {"results": []}}, {"success": False}, {"success": False, "error": "no"},
            {"success": True, "result": {"results": [None]}}, {"success": True, "result": {"results": [{"id": "a"}]}},
            {"success": True, "result": {"results": [{"id": "a", "resources": ["x"]}]}},
        )),
        (b"<html>new site</html>", changed), (rejected("Validation Error"), changed), (rejected("Not Found Error"), changed),
        (rejected("Search Error"), outage), (rejected("Internal Server Error"), outage),
        (http_error(409, rejected("Validation Error")), changed), (http_error(400, b'"Bad request - Action name not known"'), changed),
        (http_error(404, b"<html>gone</html>"), changed), (http_error(409, rejected("Search Error")), outage),
        (http_error(409, b'{"success": true, "result": {"results": []}}'), changed),
        (http_error(409, gzip.compress(rejected("Search Error")), {"Content-Encoding": "gzip"}), outage),
        (http_error(503), outage), (http_error(500, rejected("Internal Server Error")), outage),
        (cli.nzfetch.FetchError("timed out"), outage), (cli.nzfetch.Blocked("HTTP 403"), "blocked"),
    ]
    # Regression: a rejected request whose reply stalled partway ended in a traceback.
    stalled = http_error(409)
    stalled.__cause__.read = lambda *_: (_ for _ in ()).throw(TimeoutError("The read operation timed out"))
    cases.append((stalled, outage))
    for reply, expected in cases:
        code, data = run_cli(["datasets", "--limit", "5"], {ckan: reply})
        assert code == 0 and data["complete"] is False and data["ckan_count"] is None, (reply, data)
        assert data["ckan_error"]["error"] == expected, (reply, data["ckan_error"])
        process = subprocess.CompletedProcess([], code, stdout=json.dumps(data), stderr="")
        with patch.object(smoke_test, "run", return_value=process), redirect_stdout(io.StringIO()):
            result = smoke_test.test_datasets()
        assert (result is False) if expected == changed else isinstance(result, smoke_test.Skip), (reply, result)
    print(f"[PASS] fixture {len(cases)} data.govt.nz replies: a changed or rejected one fails the smoke test, an outage skips it")


def dataset_checks():
    ckan = cli.CKAN_ACTION + "package_search?q=rental+bond+data&rows=5"
    for reply in ({"success": True}, {"success": True, "result": {}}, {"success": True, "result": {"count": 3}}):
        code, data = run_cli(["datasets", "--limit", "5"], {ckan: json.dumps(reply).encode()})
        assert code == 0 and data["ckan_count"] is None and data["complete"] is False, data
        assert data["ckan_error"]["error"] == "schema_failure", data
    code, data = run_cli(["datasets", "--limit", "5"], {ckan: b'{"success": true, "result": {"results": []}}'})
    assert code == 0 and data["ckan_count"] == 0 and data["complete"] is True, data
    print("[PASS] fixture a catalogue reply without results is unknown, not zero packages")


if __name__ == "__main__":
    smoke_label_checks()
    ckan_reply_checks()
    dataset_checks()
    quarterly_checks()
    monthly_checks()
    file_discovery_checks()
    cut_off_checks()
    market_rent_checks()
    outage_checks()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
