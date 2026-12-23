#!/usr/bin/env python3
"""Deterministic repository and parser contract for Flamingo GBFS."""
from __future__ import annotations

import argparse
import io
import json
import re
import tempfile
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
import sys

sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from contract_test import audit_skill  # noqa: E402
from provenance import (  # noqa: E402
    add_spatial_arguments,
    error_envelope,
    geojson_envelope,
    parse_bbox,
    provenance,
    result_envelope,
)

import cli  # noqa: E402

DATA_COMMAND = ("discovery", "--fixture", "discovery-ok", "--json")


def invoke(arguments: list[str]) -> tuple[int, dict, str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = cli.main(arguments)
    text = stdout.getvalue()
    payload = json.loads(text) if text and ("--json" in arguments or any("geojson" in arg for arg in arguments)) else {}
    return code, payload, stderr.getvalue()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def check_provenance_contract() -> None:
    cases = (
        (DATA_COMMAND, 0),
        (("--thecolab-invalid-option", "--json"), 2),
    )
    for arguments, expected_code in cases:
        code, payload, stderr = invoke(list(arguments))
        require(code == expected_code, f"{arguments} exited {code}: {stderr}")
        require(stderr == "", stderr)
        meta = payload["meta"]
        require(bool(meta["source_url"]) and meta["publisher"] == "Flamingo", "provenance missing")
        require(meta["retrieved_at"].endswith("Z"), "retrieved_at was not UTC")
        retrieved = datetime.fromisoformat(meta["retrieved_at"].replace("Z", "+00:00"))
        require(retrieved.utcoffset() == timedelta(0), "retrieved_at was not UTC")
        require(isinstance(payload["results"], list), "results was not a list")
        if expected_code:
            require(payload["results"] == [], "error result was not empty")
            require(payload["error"]["code"] == expected_code, "error code mismatch")
            require(payload["error"]["type"] == "invalid_input", "error type mismatch")
        else:
            require("error" not in payload, "success payload contained error")

    meta = provenance("https://example.invalid/data", "Fixture publisher")
    require("licence" not in meta and "latest_data" not in meta, "unknown licence was invented")
    cached = provenance(
        "https://example.invalid/data",
        "Fixture publisher",
        licence="Fixture terms",
        latest_data="2026-09",
        retrieved_at="2026-10-01T01:02:03Z",
    )
    require(cached["licence"] == "Fixture terms" and cached["latest_data"] == "2026-09", "cached facts changed")
    require(cached["retrieved_at"] == "2026-10-01T01:02:03Z", "cached retrieval time changed")
    normalised = provenance(
        "https://example.invalid/data",
        "Fixture publisher",
        retrieved_at="2026-10-01T14:02:03+13:00",
    )
    require(normalised["retrieved_at"] == cached["retrieved_at"], "offset was not normalised to Z")
    try:
        provenance("https://example.invalid/data", "Fixture publisher", retrieved_at="2026-10-01T01:02:03")
    except ValueError:
        pass
    else:
        raise AssertionError("naive retrieval timestamp accepted")
    require(result_envelope([], cached)["results"] == [], "empty envelope dropped results")
    failure = error_envelope(4, "rate-limited", meta, retry_after="60")
    require(failure["error"]["type"] == "blocked" and failure["error"]["retry_after"] == "60", "retry_after dropped")

    require(parse_bbox("174,-37,175,-36") == (174.0, -37.0, 175.0, -36.0), "bbox parser changed")
    invalid_boxes = (
        "174,-37,175", "a,b,c,d", "nan,-37,175,-36", "174,-37,inf,-36",
        "175,-37,174,-36", "174,-36,175,-37", "-181,-37,175,-36",
        "174,-91,175,-36", "174,-37,181,-36", "174,-37,175,91", "174,-37,174,-36",
    )
    for invalid in invalid_boxes:
        try:
            parse_bbox(invalid)
        except argparse.ArgumentTypeError:
            pass
        else:
            raise AssertionError(f"invalid bbox accepted: {invalid}")
    parser = argparse.ArgumentParser()
    add_spatial_arguments(parser)
    args = parser.parse_args(["--bbox", "174,-37,175,-36", "--format", "geojson"])
    require(args.bbox == (174.0, -37.0, 175.0, -36.0) and args.format == "geojson", "spatial args changed")
    require(parser.parse_args(["--bbox=-180,-90,180,90"]).bbox == (-180.0, -90.0, 180.0, 90.0), "negative bbox split")
    collection = geojson_envelope([], meta)
    require(collection == {"type": "FeatureCollection", "features": [], "meta": meta}, "geojson envelope changed")


def check_parser_contracts() -> None:
    code, payload, stderr = invoke(list(DATA_COMMAND))
    require(code == 0 and stderr == "", stderr)
    names = [record["name"] for record in payload["results"]]
    require(names == ["system_information", "vehicle_status"], names)
    require(payload["results"][1]["url"] == cli.VEHICLE_URL, "vehicle feed URL drifted")
    require(all(record["url"].startswith("https://data.rideflamingo.com/gbfs/3/auckland/") for record in payload["results"]), "off-host feed was kept")
    require("licence" not in payload["meta"], "discovery invented a licence")
    require(payload["meta"]["latest_data"] == "2025-02-15T10:17:01+00:00", "discovery timestamp was rewritten")
    require(any("refused feed elsewhere" in item for item in payload["warnings"]), "off-host feed was not refused")
    require(any("refused feed other_city" in item for item in payload["warnings"]), "other city feed was accepted")
    require("fixture: discovery-ok" in payload["warnings"][0], "fixture was presented as live")

    code, payload, _stderr = invoke(["discovery", "--fixture", "discovery-empty", "--json"])
    require(code == 0 and payload["results"] == [], "empty feed list was not an empty success")
    require("error" not in payload, "empty feed list was an error")

    code, payload, _stderr = invoke(["system", "--fixture", "system-ok", "--json"])
    require(code == 0 and payload["results"][0]["license_id"] == "CC-BY-4.0", "license_id dropped")
    require(payload["meta"]["licence"] == "CC BY 4.0", "licence was not the stated token")
    require(payload["results"][0]["name"] == "Flamingo", "localised name was dropped")
    require(payload["results"][0]["timezone"] == "Etc/UTC", "timezone was relabelled")
    require(payload["meta"]["latest_data"] == "2026-10-11T18:12:33+00:00", "system timestamp changed")

    code, payload, stderr = invoke(["system", "--fixture", "system-no-licence", "--json"])
    require(code == 6 and stderr == "" and payload["error"]["type"] == "schema_failure", "missing licence was a success")
    require("license_id" in payload["error"]["message"], payload["error"]["message"])

    code, payload, _stderr = invoke(["vehicles", "--fixture", "vehicles-ok", "--limit", "1", "--json"])
    require(code == 0 and len(payload["results"]) == 1, "limit was ignored")
    record = payload["results"][0]
    require(record["vehicle_id"] == "scooter-a", record["vehicle_id"])
    require(record["current_range_meters"] == 12000, "range changed units")
    require("rental_uris" not in record and "route" not in record, "trajectory or deep link was emitted")
    require(payload["meta"]["latest_data"] == "2026-10-11T18:12:34+00:00", "vehicle snapshot time changed")
    require("licence" not in payload["meta"], "vehicle file invented a licence")
    require(any("source vehicle_count: 3" in item for item in payload["warnings"]), payload["warnings"])
    require(any("suppressed 1 duplicate" in item for item in payload["warnings"]), "duplicate became a track")
    require(any("not return trajectories" in item for item in payload["warnings"]), "trajectory warning missing")

    code, payload, _stderr = invoke(
        ["vehicles", "--fixture", "vehicles-ok", "--bbox", "174.6,-37.0,174.9,-36.7", "--json"]
    )
    kept = [item["vehicle_id"] for item in payload["results"]]
    require(code == 0 and kept == ["scooter-a", "scooter-c"], kept)
    scooter_c = payload["results"][1]
    require("current_range_meters" not in scooter_c, "negative range was coerced")
    require("last_reported" not in scooter_c, "naive timestamp was labelled as UTC")
    require(all("outside WGS84" not in item for item in payload["warnings"]), payload["warnings"])

    code, payload, _stderr = invoke(["vehicles", "--fixture", "vehicles-empty", "--json"])
    require(code == 0 and payload["results"] == [], "empty fleet was not an empty success")
    require(any("source vehicle_count: 0" in item for item in payload["warnings"]), "empty count was invented")
    require("error" not in payload, "empty fleet was an outage")

    code, payload, _stderr = invoke(["vehicles", "--fixture", "vehicles-version-2", "--json"])
    require(code == 6 and "3.0" in payload["error"]["message"], "version 2 was accepted")

    # GBFS 3.x minor versions (e.g. 3.1 live on Flamingo) must be accepted; 4.0 must fail closed.
    data_31, ttl_31, latest_31 = cli.gbfs_document(
        {"version": "3.1", "ttl": 60, "last_updated": "2026-12-14T18:00:00+00:00", "data": {"feeds": []}}
    )
    require(data_31 == {"feeds": []} and ttl_31 == 60 and latest_31 == "2026-12-14T18:00:00+00:00", "3.1 rejected")
    feeds_31, _w = cli.parse_feeds(
        {"feeds": [{"name": "vehicle_status", "url": cli.VEHICLE_URL}]}, 60, latest_31, version="3.1"
    )
    require(feeds_31[0]["gbfs_version"] == "3.1", "parse_feeds hardcoded 3.0")
    try:
        cli.gbfs_document({"version": "4.0", "ttl": 60, "data": {}})
    except cli.SchemaError:
        pass
    else:
        raise AssertionError("version 4.0 was accepted")

    # Float current_range_meters is valid in GBFS 3.x; non-finite and oversized ints must be suppressed cleanly.
    v_float, _w = cli.parse_vehicles(
        {"vehicles": [{"vehicle_id": "s-float", "lat": -36.85, "lon": 174.76, "current_range_meters": 5049.5}]},
        60, limit=5, bbox=None, vehicle_id=None,
    )
    require(v_float[0].get("current_range_meters") == 5049.5, "valid float range was suppressed")
    v_huge_range, w_huge_range = cli.parse_vehicles(
        {
            "vehicles": [
                {"vehicle_id": "s-huge", "lat": -36.85, "lon": 174.76, "current_range_meters": 10**400},
                {"vehicle_id": "s-inf", "lat": -36.85, "lon": 174.76, "current_range_meters": float("inf")},
                {"vehicle_id": "s-big-coord", "lat": 10**400, "lon": 174.76},
            ]
        },
        60, limit=5, bbox=None, vehicle_id=None,
    )
    by_id = {v["vehicle_id"]: v for v in v_huge_range}
    require(set(by_id) == {"s-huge", "s-inf"}, f"unexpected vehicles kept: {by_id}")
    require("current_range_meters" not in by_id["s-huge"], "oversized int range was kept")
    require("current_range_meters" not in by_id["s-inf"], "infinite range was kept")
    require(any("suppressed current_range_meters for vehicle s-huge" in item for item in w_huge_range), w_huge_range)
    require(any("suppressed vehicle s-big-coord" in item for item in w_huge_range), w_huge_range)

    # Error envelopes must report the requested command's source_url, and --format=geojson must emit JSON errors.
    code, payload, stderr = invoke(["system", "--fixture", "system-no-licence", "--json"])
    require(code == 6 and payload["meta"]["source_url"] == cli.SYSTEM_URL, f"wrong error source_url: {payload['meta']['source_url']}")
    code, payload, stderr = invoke(["vehicles", "--limit", "0", "--format=geojson"])
    require(code == 2 and stderr == "" and payload["meta"]["source_url"] == cli.VEHICLE_URL, "equals --format=geojson error failed")

    # Non-UTF-8 response body must fail closed as SchemaError, not UnicodeDecodeError traceback.
    original_fetch = cli.nzfetch.fetch_bytes
    cli.nzfetch.fetch_bytes = lambda *a, **kw: (b"\xff\xfe", "application/json", cli.SYSTEM_URL)
    prev_cache = cli.CACHE_DIR
    tmp_dir = tempfile.TemporaryDirectory()
    cli.CACHE_DIR = Path(tmp_dir.name)
    try:
        code, payload, stderr = invoke(["system", "--json"])
        require(code == 6 and stderr == "" and payload["error"]["type"] == "schema_failure", "non-UTF-8 was not schema_failure")
    finally:
        cli.nzfetch.fetch_bytes = original_fetch
        cli.CACHE_DIR = prev_cache
        tmp_dir.cleanup()

    code, payload, stderr = invoke(["vehicles", "--fixture", "transport-malformed", "--json"])
    require(code == 6 and stderr == "" and payload["error"]["type"] == "schema_failure", "malformed JSON was not typed")
    require("Traceback" not in payload["error"]["message"], "malformed JSON traced")

    code, payload, _stderr = invoke(["vehicles", "--fixture", "transport-nan", "--json"])
    require(code == 6 and payload["error"]["type"] == "schema_failure", "NaN coordinates were accepted")

    code, payload, _stderr = invoke(["vehicles", "--fixture", "transport-deep", "--json"])
    require(code == 6 and "nesting depth" in payload["error"]["message"], "deep JSON was not typed")

    code, payload, _stderr = invoke(["vehicles", "--fixture", "transport-rate-limit", "--json"])
    require(code == 4 and payload["results"] == [], "rate limit looked empty")
    require(payload["error"]["type"] == "blocked" and payload["error"]["retry_after"] == "30", payload["error"])

    code, payload, _stderr = invoke(["vehicles", "--fixture", "transport-unavailable", "--json"])
    require(code == 5 and "503" in payload["error"]["message"], "503 was not unavailable")

    code, payload, _stderr = invoke(["discovery", "--fixture", "transport-timeout", "--json"])
    require(code == 5 and "timed out" in payload["error"]["message"], "timeout was not unavailable")

    code, payload, _stderr = invoke(["system", "--fixture", "transport-off-host", "--json"])
    require(code == 7 and payload["error"]["type"] == "unsupported_operation", "off-host redirect was followed")

    code, payload, _stderr = invoke(["vehicles", "--limit", "0", "--json"])
    require(code == 2 and payload["error"]["type"] == "invalid_input", "limit 0 was accepted")
    code, payload, _stderr = invoke(["vehicles", "--limit", "101", "--json"])
    require(code == 2 and payload["error"]["type"] == "invalid_input", "limit 101 was accepted")
    code, payload, _stderr = invoke(["vehicles", "--vehicle-id", "../secret", "--json"])
    require(code == 2, "unsafe vehicle id was accepted")
    code, _payload, stderr = invoke(["vehicles", "--bbox", "175,-36,174,-37", "--json"])
    require(code == 2 and "Traceback" not in stderr, "reversed bbox traced")

    code, payload, _stderr = invoke(["vehicles", "--fixture", "vehicles-ok", "--format", "geojson", "--limit", "1"])
    require(code == 0 and payload["type"] == "FeatureCollection", "geojson type changed")
    require(payload["features"][0]["geometry"]["coordinates"] == [174.76, -36.85], "geojson axis order changed")
    require("route" not in payload["features"][0]["properties"], "geojson kept a route")
    require(payload["meta"]["publisher"] == "Flamingo", "geojson provenance missing")

    try:
        cli.parse_vehicles({"vehicles": [{}] * (cli.MAX_VEHICLES + 1)}, 60, limit=1, bbox=None, vehicle_id=None)
    except cli.SchemaError as exc:
        require(str(cli.MAX_VEHICLES) in str(exc), str(exc))
    else:
        raise AssertionError("oversized vehicle list was accepted")
    try:
        cli.gbfs_document({"version": "3.0", "ttl": True, "data": {}})
    except cli.SchemaError:
        pass
    else:
        raise AssertionError("boolean ttl was accepted")


def check_cities() -> None:
    fixtures = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
    vehicles = json.loads((fixtures / "vehicles-ok.json").read_text(encoding="utf-8"))["body"]
    system = json.loads((fixtures / "system-ok.json").read_text(encoding="utf-8"))["body"]
    requested: list[str] = []
    box = {"payload": vehicles}

    def fake(url: str, **_kwargs: object) -> tuple[bytes, str, str]:
        requested.append(url)
        return json.dumps(box["payload"]).encode("utf-8"), "application/json", url

    original, previous_cache = cli.nzfetch.fetch_bytes, cli.CACHE_DIR
    temporary = tempfile.TemporaryDirectory()
    cli.nzfetch.fetch_bytes, cli.CACHE_DIR = fake, Path(temporary.name)
    try:
        cities = ("auckland", "christchurch", "dunedin", "palmerston-north", "porirua", "tauranga", "waimakariri", "wellington")
        for city in cities:
            code, payload, stderr = invoke(["vehicles", "--city", city, "--json"])
            require(code == 0 and stderr == "", f"{city}: {payload}")
            expected = f"https://data.rideflamingo.com/gbfs/3/{city}/vehicle_status.json"
            require(requested[-1] == payload["meta"]["source_url"] == expected, f"{city} read {requested[-1]}")
            require(payload["meta"]["city"] == city, "city was not stated in meta")
        require(len(requested) == 8, "one city answered from another city's cache")
        # The captured snapshot is months old, so it must not be presented as current.
        require(any(item.startswith("stale:") for item in payload["warnings"]), payload["warnings"])
        # Human output is a snapshot, whatever its age, and an empty match is not a claim about the street.
        undated = {key: value for key, value in vehicles.items() if key != "last_updated"}
        for shape, sign in ((vehicles, "stale:"), (undated, "age of these positions is unknown"),
                            ({**vehicles, "last_updated": "2099-01-01T00:00:00Z"}, "in the future")):
            box["payload"] = shape
            for extra in ([], ["--vehicle-id", "no-such-vehicle"], ["--bbox", "170,-46,171,-45"]):
                cli.cache_path(cli.feed_url("vehicles", "porirua")).unlink(missing_ok=True)
                stdout = io.StringIO()
                with redirect_stdout(stdout):
                    code = cli.main(["vehicles", "--city", "porirua", *extra])
                text = stdout.getvalue()
                require(code == 0 and sign in text, text)
                require("current" not in re.sub("they are not current|current_range_meters", "", text), "a snapshot was called current: " + text)
                require(not extra or "No vehicles in this snapshot matched." in text, text)
            code, payload, _stderr = invoke(["vehicles", "--city", "porirua", "--json"])
            require(not any("current" in re.sub("they are not current|current_range_meters", "", w) for w in payload["warnings"]), payload["warnings"])
        fresh = {**vehicles, "last_updated": datetime.now().astimezone().isoformat(timespec="seconds")}
        box["payload"] = fresh
        code, payload, _stderr = invoke(["vehicles", "--city", "dunedin", "--json"])
        cli.cache_path(cli.feed_url("vehicles", "dunedin")).unlink(missing_ok=True)
        code, payload, _stderr = invoke(["vehicles", "--city", "dunedin", "--json"])
        require(code == 0 and not any(item.startswith("stale:") for item in payload["warnings"]), "fresh data marked stale")
        # A city path that serves another city's system is an error, not an answer.
        box["payload"] = system
        code, payload, _stderr = invoke(["system", "--city", "wellington", "--json"])
        require(code == 6 and "does not match" in payload["error"]["message"], payload)
        require(payload["meta"]["source_url"].endswith("/wellington/system_information.json"), "error lost its city")
        # Regression: a redirect to another city's feed was shown, and kept, as the city asked for.
        cli.cache_path(cli.feed_url("vehicles", "wellington")).unlink(missing_ok=True)
        box["payload"] = vehicles
        cli.nzfetch.fetch_bytes = lambda url, **kwargs: (*fake(url, **kwargs)[:2], url.replace("wellington", "auckland"))
        for _ in range(2):
            code, payload, _stderr = invoke(["vehicles", "--city", "wellington", "--json"])
            require(code == 6 and payload["results"] == [] and "another city" in payload["error"]["message"], payload)
        cli.nzfetch.fetch_bytes = fake
        before = len(requested)
        for bad in ("hamilton", "../auckland", "Auckland", ""):
            code, payload, _stderr = invoke(["vehicles", f"--city={bad}", "--json"])
            require(code == 2 and payload["error"]["type"] == "invalid_input", f"city {bad!r} accepted")
        require(len(requested) == before, "an unknown city reached the network")
    finally:
        cli.nzfetch.fetch_bytes, cli.CACHE_DIR = original, previous_cache
        temporary.cleanup()


def check_ttl_cache() -> None:
    fixture = json.loads((Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "discovery-ok.json").read_text(encoding="utf-8"))
    raw = json.dumps(fixture["body"]).encode("utf-8")
    calls = {"n": 0}

    def fake(url: str, **kwargs: object) -> tuple[bytes, str, str]:
        calls["n"] += 1
        require(kwargs.get("timeout") == 10, "timeout was not 10 seconds")
        require(kwargs.get("allowed_hosts") == cli.ALLOWED_HOSTS, "host allowlist widened")
        require(kwargs.get("max_bytes") == cli.MAX_RESPONSE_BYTES, "byte cap changed")
        require(kwargs.get("browser_headers") is False, "browser header set was enabled")
        headers = kwargs.get("headers")
        require(isinstance(headers, dict) and headers.get("User-Agent") == cli.USER_AGENT, "User-Agent changed")
        require(url == cli.GBFS_URL, url)
        return raw, "application/json", url

    original = cli.nzfetch.fetch_bytes
    cli.nzfetch.fetch_bytes = fake
    previous_cache = cli.CACHE_DIR
    temporary = tempfile.TemporaryDirectory()
    cli.CACHE_DIR = Path(temporary.name)
    try:
        code, payload, stderr = invoke(["discovery", "--json"])
        require(code == 0 and stderr == "" and calls["n"] == 1, stderr or str(code))
        code, again, _stderr = invoke(["discovery", "--json"])
        require(code == 0 and calls["n"] == 1, "ttl cache refetched the same feed")
        require(again["meta"]["retrieved_at"] == payload["meta"]["retrieved_at"], "cache minted a new retrieval time")
        require(any("cached within feed ttl" in item for item in again["warnings"]), "cache hit was unmarked")

        cli.store_cache(cli.GBFS_URL, fixture["body"] and json.dumps(fixture["body"]), "2020-01-01T00:00:00Z", 60)
        code, _payload, _stderr = invoke(["discovery", "--json"])
        require(code == 0 and calls["n"] == 2, "stale ttl cache suppressed a refresh")

        zero = json.loads(json.dumps(fixture["body"]))
        zero["ttl"] = 0
        raw_box = {"raw": json.dumps(zero).encode("utf-8")}

        def fake_zero(url: str, **kwargs: object) -> tuple[bytes, str, str]:
            calls["n"] += 1
            return raw_box["raw"], "application/json", url

        cli.cache_path(cli.GBFS_URL).unlink(missing_ok=True)
        cli.nzfetch.fetch_bytes = fake_zero
        code, _payload, _stderr = invoke(["discovery", "--json"])
        code, _payload, _stderr = invoke(["discovery", "--json"])
        require(calls["n"] == 4, "ttl 0 was cached and polled less than once per call")
    finally:
        cli.nzfetch.fetch_bytes = original
        cli.CACHE_DIR = previous_cache
        temporary.cleanup()


def check_live_http_errors() -> None:
    """The status decides, so a reply that stalls after it changes nothing. Regression: 401 was called a changed address."""
    class Stalled(io.BytesIO):
        def read(self, *args: object) -> bytes:
            raise TimeoutError("timed out")

    previous_cache = cli.CACHE_DIR
    with tempfile.TemporaryDirectory() as folder:
        cli.CACHE_DIR = Path(folder)
        try:
            for status, expected in ((401, 4), (403, 4), (429, 4), (404, 6), (408, 5), (500, 5), (503, 5)):
                error = urllib.error.HTTPError(cli.GBFS_URL, status, "x", {}, Stalled())
                opener = mock.Mock()
                opener.open.side_effect = error
                with mock.patch.object(cli.nzfetch.urllib.request, "build_opener", return_value=opener):
                    code, payload, _stderr = invoke(["discovery", "--json"])
                require(code == expected and "error" in payload and opener.open.called, f"HTTP {status} with a stalled reply is exit {expected}, not {code}")
        finally:
            cli.CACHE_DIR = previous_cache


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_provenance_contract()
        check_parser_contracts()
        check_cities()
        check_ttl_cache()
        check_live_http_errors()
        result["checks"].extend(("provenance", "json_errors", "cached_metadata", "spatial_contract", "gbfs_fixtures", "cities", "ttl_cache"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
