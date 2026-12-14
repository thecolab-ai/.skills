#!/usr/bin/env python3
import json
import os
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"


def run(args: list) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI)] + args,
        capture_output=True,
        text=True,
        cwd=str(SKILL_DIR),
        timeout=30,
    )


def test(name: str, fn):
    try:
        ok = fn()
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}")
        return ok
    except Exception as e:
        print(f"[FAIL] {name}")
        print(f"  error: {e}")
        return False


results = []


def test_akl_fixture():
    import importlib.util
    from unittest.mock import patch

    spec = importlib.util.spec_from_file_location("nz_airports_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    record = module.normalize_akl_fids(
        {
            "id": "flight-1",
            "attributes": {
                "iataCode": ["NZ 123"],
                "codeshares": [["UA 999"]],
                "range": "domestic",
                "destination": {"city": "Wellington", "airportCode": "WLG"},
                "time": {"scheduled": "2026-07-19T08:00:00Z", "status": "On time"},
            },
        },
        "departures",
    )
    assert record["primary_flight"] == "NZ123"
    assert record["flight_numbers"] == ["NZ123", "UA999"]
    assert record["destination_airport_code"] == "WLG"
    assert record["is_domestic"] is True

    chc = module.normalize_chc(
        {
            "flightNumbers": ["NZ 515", "SQ4360"],
            "airports": ["Auckland"],
            "airlineCode": "NZ",
            "airlineName": "Air New Zealand",
            "scheduled": "Tue 7:25 AM",
            "estimateActual": "Tue 7:20 AM",
            "gate": "18",
            "status": "Landed",
        },
        "arrivals",
        "Domestic",
    )
    assert chc["primary_flight"] == "NZ515" and chc["origin"] == "Auckland" and chc["is_domestic"] is True

    zqn = module.normalize_zqn(
        {
            "flightList": ["JQ 293"],
            "from": "Auckland",
            "destination": "Queenstown",
            "schDate": "2026-12-15",
            "schTime": "09:15",
            "isDomestic": True,
            "status": "On Time",
        },
        "arrivals",
    )
    assert zqn["primary_flight"] == "JQ293" and zqn["airline_code"] == "JQ" and zqn["scheduled"] == "2026-12-15 09:15"

    wlg_html = (
        '<html><script data-flights type="application/json">'
        '{"day":"2026-12-15","last_updated":"1m","flights":[{"flight_number":"NZ 5300","place":"Nelson",'
        '"carrier_code":"NZ","carrier_name":"Air New Zealand","scheduled":"06:55","estimated":"06:50",'
        '"gate":"9","status_text":"Arrived","zone":"D"}]}'
        "</script></html>"
    )
    wlg_board = module.parse_wlg_html(wlg_html, "arrivals", "https://www.wellingtonairport.co.nz/flights/?direction=A")
    assert wlg_board["total_flights"] == 1 and wlg_board["flights"][0]["primary_flight"] == "NZ5300"

    # Lowercase --airport must be accepted by argparse
    parsed_args = module.build_parser().parse_args(["arrivals", "--airport", "chc", "--json"])
    assert parsed_args.airport == "CHC"

    # ADS-B fetch failures must fail closed (raise SystemExit with non-zero code), never return empty success
    import contextlib
    import io
    with contextlib.redirect_stderr(io.StringIO()):
        with patch.object(module.nzfetch, "fetch_bytes", side_effect=module.nzfetch.Blocked("blocked")):
            try:
                module.request_adsb_aircraft("AKL")
            except SystemExit as exc:
                assert exc.code == 4, f"expected exit 4 for blocked ADS-B, got {exc.code}"
            else:
                raise AssertionError("request_adsb_aircraft swallowed Blocked error")

        with patch.object(module.nzfetch, "fetch_bytes", return_value=(b"not json", "application/json", "https://api.adsb.lol/")):
            try:
                module.request_adsb_aircraft("AKL")
            except SystemExit as exc:
                assert exc.code == 6, f"expected exit 6 for invalid ADS-B JSON, got {exc.code}"
            else:
                raise AssertionError("request_adsb_aircraft swallowed invalid JSON")

    print("[PASS] fixture Auckland/CHC/ZQN/WLG/ADS-B parsers, lowercase airport, and fail-closed ADS-B")
    return True


results.append(test("fixture airport flight parser", test_akl_fixture))


def test_partial_lookup_human_output_fixture():
    import contextlib
    import importlib.util
    import io
    from unittest.mock import patch

    spec = importlib.util.spec_from_file_location("nz_airports_cli_partial", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    # 1. Zero matches with failed boards must not report conclusive "No matching flights currently listed."
    #    and must surface the failed boards in human output.
    partial_empty = {
        "query": "NZ123",
        "airport": None,
        "fetched_at": "2026-12-15T00:00:00+00:00",
        "total_matches": 0,
        "flights": [],
        "errors": [
            {
                "airport": "AKL",
                "direction": "arrivals",
                "code": 3,
                "error": "AKL FIDS requires AKL_API_USERNAME and AKL_API_PASSWORD",
            },
            {
                "airport": "WLG",
                "direction": "departures",
                "code": 5,
                "error": "upstream timeout",
            },
        ],
    }
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        module.emit_flight_matches(partial_empty, as_json=False)
    out = buf.getvalue()
    assert "No matching flights currently listed." not in out, (
        f"incomplete lookup falsely reported conclusive empty result: {out!r}"
    )
    assert "AKL arrivals" in out and "WLG departures" in out, (
        f"failed boards missing from human flight output: {out!r}"
    )
    assert "upstream timeout" in out, f"error detail missing from human flight output: {out!r}"

    # 2. Matches with failed boards must still surface failed boards in human output.
    partial_match = {
        "query": "NZ515",
        "airport": None,
        "fetched_at": "2026-12-15T00:00:00+00:00",
        "total_matches": 1,
        "flights": [
            {
                "airport": "CHC",
                "direction": "arrivals",
                "flight_numbers": ["NZ515"],
                "primary_flight": "NZ515",
                "origin": "Auckland",
                "scheduled": "Tue 7:25 AM",
                "status": "Landed",
            }
        ],
        "errors": [
            {
                "airport": "AKL",
                "direction": "arrivals",
                "code": 3,
                "error": "missing AKL credentials",
            }
        ],
    }
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        module.emit_flight_matches(partial_match, as_json=False)
    out = buf.getvalue()
    assert "CHC arrivals" in out and "NZ515" in out, f"matched flight missing: {out!r}"
    assert "AKL arrivals" in out and "missing AKL credentials" in out, (
        f"failed board missing when matches exist: {out!r}"
    )

    # 3. Complete lookup with zero matches and no errors keeps normal message.
    complete_empty = {
        "query": "NZ999",
        "airport": None,
        "fetched_at": "2026-12-15T00:00:00+00:00",
        "total_matches": 0,
        "flights": [],
    }
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        module.emit_flight_matches(complete_empty, as_json=False)
    out = buf.getvalue()
    assert "No matching flights currently listed." in out, f"unexpected complete empty output: {out!r}"
    assert "Unavailable boards" not in out, f"unexpected errors section on complete lookup: {out!r}"

    # 4. Multi-board human output surfaces failed boards too.
    partial_boards = {
        "direction": "arrivals",
        "fetched_at": "2026-12-15T00:00:00+00:00",
        "airports": [
            {
                "airport": "CHC",
                "direction": "arrivals",
                "source": "Christchurch Airport",
                "total_flights": 0,
                "returned": 0,
                "flights": [],
            }
        ],
        "errors": [
            {
                "airport": "AKL",
                "direction": "arrivals",
                "code": 3,
                "error": "missing AKL credentials",
            }
        ],
    }
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        module.emit_boards(partial_boards, as_json=False)
    out = buf.getvalue()
    assert "CHC arrivals" in out and "AKL arrivals" in out and "missing AKL credentials" in out, (
        f"failed board missing from multi-board human output: {out!r}"
    )

    # 5. End-to-end cmd_flight offline probe (AKL fails, others empty).
    def fake_fetch(code: str, direction: str, source: str | None = None):
        if code == "ZQN":
            module.die("ZQN unavailable", 5)
        return module.board_result(code, direction, [], "")

    args = module.build_parser().parse_args(["flight", "NZ123"])
    buf = io.StringIO()
    with (
        patch.object(module, "_has_akl_fids_creds", return_value=False),
        patch.object(module, "fetch_board", side_effect=fake_fetch),
        contextlib.redirect_stdout(buf),
    ):
        module.cmd_flight(args)
    out = buf.getvalue()
    assert "No matching flights currently listed." not in out, f"cmd_flight hid partial failure: {out!r}"
    assert "AKL arrivals" in out and "ZQN arrivals" in out and "ZQN unavailable" in out, (
        f"cmd_flight human output did not list failed boards: {out!r}"
    )

    print("[PASS] fixture partial lookup human output surfaces failed boards")
    return True


results.append(test("fixture partial lookup human output", test_partial_lookup_human_output_fixture))


def is_transient(stderr: str) -> bool:
    low = stderr.lower()
    return any(tok in low for tok in ("network error", "blocked", "timed out", "timeout", "http 5", "unavailable"))


def test_live_public_board(code: str, extra_args: list[str] | None = None):
    args = ["arrivals", "--airport", code, "--limit", "3", "--json"] + (extra_args or [])
    result = run(args)
    if result.returncode != 0:
        if is_transient(result.stderr):
            print(f"  [SKIP] {code} upstream unavailable: {result.stderr.strip()[:160]}")
            return True
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("flights"), list):
        print(f"  stdout: {result.stdout[:200]}")
        print(f"  Expected flights[] in {code} arrivals response")
        return False
    return True


results.append(test("live arrivals CHC returns flights[] (keyless)", lambda: test_live_public_board("CHC")))
results.append(test("live arrivals WLG returns flights[] (keyless)", lambda: test_live_public_board("WLG")))
results.append(test("live arrivals AKL ADS-B returns flights[] (keyless)", lambda: test_live_public_board("AKL", ["--source", "adsb"])))


def test_help():
    result = run(["--help"])
    return result.returncode == 0


results.append(test("--help exits 0", test_help))


def test_airports():
    result = run(["airports", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("airports"), list) or len(data["airports"]) < 1:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected airports[] with at least one result")
        return False
    codes = [a.get("code") for a in data["airports"]]
    if "AKL" not in codes:
        print("  Expected AKL in airport list")
        return False
    return True


results.append(test("airports returns airports[] containing AKL", test_airports))


def test_arrivals_akl():
    if not (os.environ.get("AKL_API_USERNAME") and os.environ.get("AKL_API_PASSWORD")):
        print("  [SKIP] missing configuration: AKL_API_USERNAME/AKL_API_PASSWORD")
        return True
    result = run(["arrivals", "--airport", "AKL", "--limit", "3", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("flights"), list):
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected flights[] in arrivals response")
        return False
    return True


results.append(test("arrivals AKL returns flights[]", test_arrivals_akl))


def test_departures_akl():
    if not (os.environ.get("AKL_API_USERNAME") and os.environ.get("AKL_API_PASSWORD")):
        print("  [SKIP] missing configuration: AKL_API_USERNAME/AKL_API_PASSWORD")
        return True
    result = run(["departures", "--airport", "AKL", "--limit", "3", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("flights"), list):
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected flights[] in departures response")
        return False
    return True


results.append(test("departures AKL returns flights[]", test_departures_akl))

if all(results):
    print("All tests passed.")
    sys.exit(0)
else:
    print(f"{results.count(False)} test(s) failed.")
    sys.exit(1)
