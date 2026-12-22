#!/usr/bin/env python3
"""Deterministic repository and XML namespace contract test for metservice-nz."""
from __future__ import annotations

import importlib.util
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402


def run_warnings_namespace_tests() -> None:
    spec = importlib.util.spec_from_file_location("metservice_contract_cli", Path(__file__).with_name("cli.py"))
    assert spec and spec.loader
    cli = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)

    valid_atom = """<?xml version="1.0" encoding="utf-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <title>Current Watches, Warnings and Advisories</title>
      <updated>2026-12-14T20:12:30+13:00</updated>
      <entry>
        <title>Heavy Rain Warning</title>
        <id>urn:test:1</id>
      </entry>
    </feed>"""
    parsed = cli.parse_warnings_atom(valid_atom)
    assert len(parsed["entries"]) == 1 and parsed["entries"][0]["title"] == "Heavy Rain Warning"

    for bad_feed, label in (
        ('<feed xmlns="http://example.com/wrong-atom"><entry><title>Heavy Rain Warning</title></entry></feed>', "wrong Atom namespace"),
        ("<feed><entry><title>Heavy Rain Warning</title></entry></feed>", "missing Atom namespace"),
        ("<html><body>not an atom feed</body></html>", "HTML shell"),
    ):
        try:
            cli.parse_warnings_atom(bad_feed)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{label} returned empty warnings instead of failing closed")

    for bad_cap, label in (
        ('<alert xmlns="http://example.com/wrong-cap"><info><headline>Storm</headline></info></alert>', "wrong CAP namespace"),
        ("<alert><info><headline>Storm</headline></info></alert>", "missing CAP namespace"),
    ):
        try:
            cli.parse_cap_alert(bad_cap)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{label} returned empty detail instead of failing closed")

    with patch.object(
        cli,
        "fetch_xml",
        return_value='<feed xmlns="http://example.com/wrong-atom"><entry><title>Red Warning</title></entry></feed>',
    ):
        err_buf = io.StringIO()
        try:
            with redirect_stderr(err_buf):
                cli.scrape_warnings()
        except SystemExit as exc:
            assert exc.code == 6, f"expected exit 6 on wrong-namespace warnings feed, got {exc.code}"
        else:
            raise AssertionError("scrape_warnings exited cleanly with zero warnings on wrong XML namespace")


def load_cli():
    spec = importlib.util.spec_from_file_location("metservice_contract_cli", Path(__file__).with_name("cli.py"))
    assert spec and spec.loader
    cli = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)
    return cli


def run_location_tests() -> None:
    """`now --location -37.0,175.5`, as documented, used to fail in argparse."""
    cli = load_cli()
    for argv in (
        ["now", "--location", "-37.0,175.5"],
        ["now", "--location=-37.0,175.5"],
        ["now", "-37.0,175.5"],
        ["now", "--location", "-37.0, 175.5", "--json"],
    ):
        seen = []
        conditions = lambda loc: seen.append(loc) or {"time": "2026-12-22T01:00:00Z"}  # noqa: E731
        with patch.object(cli, "fetch_current_conditions", side_effect=conditions), \
                patch.object(cli, "emit"), redirect_stderr(io.StringIO()):
            try:
                cli.main(argv)
            except SystemExit as exc:
                raise AssertionError(f"{argv} exited {exc.code}") from exc
        assert (seen[0]["lat"], seen[0]["lon"]) == (-37.0, 175.5), argv


def run_observed_tests() -> None:
    cli = load_cli()
    now = cli.dt.datetime.now(cli.dt.timezone.utc)

    def report(station, minutes_ago, **extra):
        return {
            "icaoId": station, "obsTime": int(now.timestamp()) - minutes_ago * 60, "temp": 18, "dewp": 8, "wdir": 160,
            "wspd": 10, "altim": 1013, "rawOb": f"METAR {station} synthetic", **extra,
        }

    def observed(argv, answer):
        out, err, code = io.StringIO(), io.StringIO(), 0
        with patch.object(cli.nzfetch, "fetch_text", return_value=answer), redirect_stdout(out), redirect_stderr(err):
            try:
                cli.main(["observed", *argv])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    feed = json.dumps([report("NZWN", 90, temp=1), report("NZWN", 20, wgst=20), report("NZAA", 170, wdir="VRB", temp=None)])
    code, out, err = observed(["--json"], feed)
    assert code == 0, err
    payload = json.loads(out)
    rows = {r["station"]: r for r in payload["results"]}
    assert set(rows) == {"NZWN", "NZAA"} and rows["NZWN"]["temp_c"] == 18, "the newest report must win"
    assert (rows["NZWN"]["wind_kmh"], rows["NZWN"]["gust_kmh"]) == (18.5, 37.0) and not rows["NZWN"]["stale"]
    assert rows["NZAA"]["stale"] and rows["NZAA"]["wind_variable"] and rows["NZAA"]["temp_c"] is None
    assert rows["NZWN"]["observed_at"][-6:] in ("+13:00", "+12:00")
    assert "Not a MetService forecast" in payload["meta"]["label"] and "NZCH" in payload["meta"]["airports_without_a_report"]
    ahead = json.dumps([report("NZAA", 15, temp=17), report("NZAA", -60, temp=35), report("NZWN", -5), report("NZCH", -60)])
    payload = json.loads(observed(["--json"], ahead)[1])
    rows = {r["station"]: r for r in payload["results"]}
    assert (rows["NZAA"]["temp_c"], rows["NZWN"]["age_hours"], set(rows)) == (17, 0, {"NZAA", "NZWN"}), "a future report must not win"
    assert payload["meta"]["airports_with_future_reports_ignored"] == ["NZAA", "NZCH"], payload["meta"]
    code, out, err = observed(["NZCH"], ahead)
    assert code == 5 and "dated in the future" in err, err
    code, out, _ = observed(["--location", "-41.3,174.8"], feed)
    assert code == 0 and "Wellington Airport (NZWN, 3.5 km away)" in out and "Not a MetService forecast" in out, out
    # Regression: longitude first, a lost minus sign or another country was answered with Auckland, 6,003 km away.
    for place in ("174.78,-41.29", "41.29,174.78", "-33.87,151.21", "nan,174.78", "-41.29,inf", "-41.29", "-29.03,167.95", "-43.95,-176.55"):
        for argv in ([f"--location={place}"], [place] if place[0] != "-" else ["--", place]):
            code, out, err = observed([*argv], feed)
            assert code == 1 and not out and ("coordinates" in err or "too far" in err or "Unknown location" in err), (argv, code, out, err)
    code, out, _ = observed(["--location=-34.43,172.68"], feed)
    assert code == 0 and "Auckland Airport (NZAA, 34" in out, f"Cape Reinga is close enough to answer: {out}"
    code, out, err = observed(["NZCH"], feed)
    assert code == 5 and "no report" in err and not out, "a silent airport must not be answered with another one"
    for answer, expected in (("", 5), ("[]", 5), ("<html>", 6), ("{}", 6), (json.dumps([{"icaoId": "NZWN"}]), 6)):
        code, out, _ = observed(["NZWN"], answer)
        assert code == expected and not out, (answer, code)
    # When clocks go back, 02:15 NZST is later than 02:50 NZDT.
    late = {s: {"station": s, "observed_at": t} for s, t in (("NZAA", "2026-04-05T02:50:00+13:00"), ("NZWN", "2026-04-05T02:15:00+12:00"))}
    with patch.object(cli, "parse_observations", return_value=late):
        assert json.loads(observed(["--json"], feed)[1])["meta"]["latest_data"] == "2026-04-05T02:15:00+12:00"
    code, _, err = observed(["atlantis"], feed)
    assert code != 0 and "Unknown location" in err


def main() -> int:
    result = audit_skill(SKILL_DIR)
    try:
        run_warnings_namespace_tests()
        run_location_tests()
        run_observed_tests()
    except (AssertionError, Exception) as exc:
        result["ok"] = False
        result["errors"].append(f"parser contract failed: {type(exc).__name__}: {exc}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
