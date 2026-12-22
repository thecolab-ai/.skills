#!/usr/bin/env python3
import json
import importlib.util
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


def test_fixture_weather_helpers():
    import io
    from contextlib import redirect_stdout
    from types import SimpleNamespace
    from unittest.mock import patch

    spec = importlib.util.spec_from_file_location("metservice_cli", CLI)
    cli = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)
    location = cli.resolve_location("auckland")
    assert location["name"] == "Auckland CBD" and cli.deg_to_compass(225) == "SW" and cli.num(12.345, 1) == "12.3"

    # Regression: cloud.cover 0-1 fraction must scale to percentage (0-100).
    assert cli.cloud_pct(0.65) == 65.0 and cli.cloud_pct(1.0) == 100.0 and cli.cloud_pct(0.0) == 0.0

    # Regression: official CAP Atom + CAP XML alert parsing and fail-closed on malformed XML.
    atom_xml = """<?xml version="1.0" encoding="utf-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <title>Current Watches, Warnings and Advisories</title>
      <updated>2026-12-14T20:12:30+13:00</updated>
      <rights>Licensed under Creative Commons BY 4.0.</rights>
      <entry>
        <title>Heavy Rain Watch</title>
        <id>urn:test:1</id>
        <summary>A period of heavy rain.</summary>
        <updated>2026-12-14T20:12:30+13:00</updated>
        <link rel="related" type="application/cap+xml" href="https://alerts.metservice.com/cap/alert?id=1"/>
      </entry>
    </feed>"""
    cap_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
      <info>
        <headline>Heavy Rain Watch</headline>
        <description>A period of heavy rain.</description>
        <instruction>Action: Monitor for updates.</instruction>
        <onset>2026-12-15T06:00:00+13:00</onset>
        <expires>2026-12-15T17:00:00+13:00</expires>
        <parameter><valueName>ColourCode</valueName><value>Yellow</value></parameter>
        <area><areaDesc>The Tararua Range</areaDesc></area>
      </info>
    </alert>"""
    parsed = cli.parse_warnings_atom(atom_xml)
    assert len(parsed["entries"]) == 1 and parsed["entries"][0]["title"] == "Heavy Rain Watch"
    detail = cli.parse_cap_alert(cap_xml)
    assert detail["level"] == "Yellow" and detail["areas"] == "The Tararua Range"
    for bad_feed, label in (
        ("<html><body>not an atom feed</body></html>", "HTML shell"),
        (
            '<feed xmlns="http://example.com/wrong-atom"><entry><title>Heavy Rain Warning</title></entry></feed>',
            "wrong XML namespace",
        ),
        (
            "<feed><entry><title>Heavy Rain Warning</title></entry></feed>",
            "missing Atom XML namespace",
        ),
    ):
        try:
            cli.parse_warnings_atom(bad_feed)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{label} must fail closed instead of returning empty warnings")

    for bad_cap, label in (
        ('<alert xmlns="http://example.com/wrong-cap"><info><headline>Storm</headline></info></alert>', "wrong CAP namespace"),
        ("<alert><info><headline>Storm</headline></info></alert>", "missing CAP namespace"),
    ):
        try:
            cli.parse_cap_alert(bad_cap)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{label} must fail closed instead of returning empty CAP detail")

    # End-to-end scrape_warnings must fail closed (exit 6) on a wrong-namespace feed, never report 0 warnings.
    with patch.object(
        cli,
        "fetch_xml",
        return_value='<feed xmlns="http://example.com/wrong-atom"><entry><title>Red Warning</title></entry></feed>',
    ):
        try:
            cli.scrape_warnings()
        except SystemExit as exc:
            assert exc.code == 6, f"expected exit 6 on wrong-namespace warnings feed, got {exc.code}"
        else:
            raise AssertionError("scrape_warnings must fail closed on wrong XML namespace")

    # Regression: cmd_marine --json must still emit valid JSON when inland (no wave data).
    buf = io.StringIO()
    with patch.object(cli, "fetch_marine_forecast", return_value={"location": location, "hours": [{"time": "2026-12-14T00:00:00Z", "waveHeightM": None}]}):
        with redirect_stdout(buf):
            cli.cmd_marine(SimpleNamespace(location_pos="auckland", location=None, json=True))
    marine_json = json.loads(buf.getvalue())
    assert marine_json["location"]["name"] == "Auckland CBD"
    return True


results.append(test("fixture location, CAP warnings parser, cloud scaling, and marine JSON", test_fixture_weather_helpers))


def test_help():
    result = run(["--help"])
    return result.returncode == 0


results.append(test("--help exits 0", test_help))


def test_warnings():
    # CRITICAL: must work without METOCEAN_API_KEY via official CC BY 4.0 CAP Atom feed
    result = run(["warnings", "--json"])
    if result.returncode != 0:
        detail = (result.stderr + result.stdout).lower()
        if any(m in detail for m in ("network error", "blocked", "timed out", "http 403", "http 429", "http 5")):
            print(f"[SKIP] MetService CAP warnings unavailable: {result.stderr.strip()[:200]}")
            return None
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("warnings"), list) or "alerts.metservice.com/cap/atom" not in str(data.get("source", "")):
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected warnings[] from official CAP Atom feed")
        return False
    return True


w_ok = test_warnings()
if w_ok is True:
    print("[PASS] live warnings returns official CAP warnings[] (no API key needed)")
    results.append(True)
elif w_ok is False:
    print("[FAIL] live warnings returns official CAP warnings[] (no API key needed)")
    results.append(False)


def test_observed():
    result = run(["observed", "--json"])
    if result.returncode in (4, 5):
        print(f"[SKIP] airport observations unavailable: {result.stderr.strip()[:200]}")
        return None
    data = json.loads(result.stdout)
    return "Not a MetService forecast" in data["meta"]["label"] and any(r["temp_c"] is not None for r in data["results"])


o_ok = test_observed()
if o_ok is not None:
    print(f"[{'PASS' if o_ok else 'FAIL'}] live observed returns airport measurements (no API key needed)")
    results.append(o_ok)


def test_locations():
    result = run(["locations", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data, list) or len(data) < 1:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected list of locations")
        return False
    return True


results.append(test("locations returns list of known locations", test_locations))


def test_now():
    if not os.environ.get("METOCEAN_API_KEY"):
        print("[SKIP] now auckland requires METOCEAN_API_KEY")
        return None
    result = run(["now", "auckland", "--json"])
    if result.returncode != 0:
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data, dict):
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected dict response from now")
        return False
    return True


n_ok = test_now()
if n_ok is True:
    print("[PASS] live now auckland returns dict")
    results.append(True)
elif n_ok is False:
    print("[FAIL] live now auckland returns dict")
    results.append(False)

if all(results):
    print("All tests passed.")
    sys.exit(0)
else:
    print(f"{results.count(False)} test(s) failed.")
    sys.exit(1)
