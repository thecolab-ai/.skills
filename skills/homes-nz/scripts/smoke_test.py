#!/usr/bin/env python3
import json
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"

# Known regression test property
REGRESSION_ADDRESS = "65 Riverside Drive Whangarei"
REGRESSION_PROPERTY_ID = "c1bf1078-9c44-4f03-b9e0-b2ada7a4f992"

# Suburb regression tests: these use "SuburbName CityName" format which
# previously triggered a bug where resolve_suburb returned no results.
SUBURB_TESTS = [
    ("Riverside Whangarei", 1413),
    ("Ponsonby Auckland", 1279),
    ("Kelburn Wellington", 670),
]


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


def test_property_card_fixture():
    import importlib.util
    import io
    from contextlib import redirect_stdout
    from types import SimpleNamespace
    from unittest.mock import patch

    spec = importlib.util.spec_from_file_location("homes_nz_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    record = module.parse_card(
        {
            "property_id": 123,
            "state": 2,
            "price": 750000,
            "property_details": {"display_address": "1 Example Street", "num_bedrooms": 3},
            "point": {"lat": -36.85, "long": 174.76},
            "url": "/address/example",
        }
    )
    assert record["property_id"] == 123
    assert record["address"] == "1 Example Street"
    assert record["bedrooms"] == 3
    assert record["homes_estimate"]["value"] == 750000
    assert record["url"] == "https://homes.co.nz/address/example", f"double /address/ bug: {record['url']}"
    assert module.source_url("/auckland/northcote/1-example/abc") == "https://homes.co.nz/address/auckland/northcote/1-example/abc"

    # Regression: nearby must filter comparables to distance_m <= radius.
    origin_card = {
        "property_id": "src-1",
        "property_details": {"display_address": "Origin"},
        "point": {"lat": -36.85, "long": 174.76},
    }
    near_card = {
        "property_id": "near-1",
        "property_details": {"display_address": "Near"},
        "point": {"lat": -36.8502, "long": 174.76},  # ~22 m
    }
    far_card = {
        "property_id": "far-1",
        "property_details": {"display_address": "Corner"},
        "point": {"lat": -36.8509, "long": 174.7611},  # ~140 m (inside 100m bbox corner, outside 100m radius)
    }
    unknown_card = {
        "property_id": "unknown-1",
        "property_details": {"display_address": "Unknown Distance"},
    }
    with patch.object(module, "get_cards", return_value={"src-1": origin_card}), patch.object(
        module, "request_json", return_value={"cards": [near_card, far_card, unknown_card], "map_items": []}
    ):
        res = module.nearby(SimpleNamespace(property_id="src-1", radius=100, limit=10))
    ids = [c["property_id"] for c in res["comparables"]]
    assert ids == ["near-1"], f"expected only within-radius comparables, got {res['comparables']}"

    # Regression: 0 bedrooms must render as '0 bed', not '- bed'.
    buf = io.StringIO()
    with redirect_stdout(buf):
        module.print_address({"count": 1, "query": "studio", "elapsed_ms": 1, "matches": [{"property_id": "1", "title": "Studio", "bedrooms": 0, "bathrooms": 1}]})
    assert "0 bed" in buf.getvalue(), buf.getvalue()

    # Regression: invalid radius/limit fail with exit code 2 before network.
    bad_radius = run(["nearby", REGRESSION_PROPERTY_ID, "--radius", "0", "--json"])
    assert bad_radius.returncode == 2, (bad_radius.returncode, bad_radius.stderr)
    bad_limit = run(["nearby", REGRESSION_PROPERTY_ID, "--limit", "-1", "--json"])
    assert bad_limit.returncode == 2, (bad_limit.returncode, bad_limit.stderr)

    print("[PASS] fixture property-card URL, nearby radius filter, zero-count formatting, and input guards")
    return True


results.append(test("fixture property card parser", test_property_card_fixture))


def test_help():
    result = run(["--help"])
    return result.returncode == 0


results.append(test("--help exits 0", test_help))


def is_network_outage(stderr: str) -> bool:
    low = stderr.lower()
    return any(m in low for m in ("network error", "blocked after", "timed out", "http 403", "http 429", "http 5"))


def test_address_regression():
    result = run(["address", REGRESSION_ADDRESS, "--json"])
    if result.returncode != 0:
        if is_network_outage(result.stderr):
            print(f"[SKIP] homes.co.nz upstream unavailable: {result.stderr.strip()[:200]}")
            raise SystemExit(0)
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("matches"), list) or len(data["matches"]) < 1:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected matches[] with at least one result")
        return False
    found_id = None
    for match in data["matches"]:
        if match.get("property_id") == REGRESSION_PROPERTY_ID:
            found_id = match["property_id"]
            break
    if not found_id:
        returned_ids = [m.get("property_id") for m in data["matches"]]
        print(f"  REGRESSION FAIL: expected property_id {REGRESSION_PROPERTY_ID}")
        print(f"  Got: {returned_ids}")
        return False
    return True


results.append(test(
    f"live address '{REGRESSION_ADDRESS}' returns property_id {REGRESSION_PROPERTY_ID}",
    test_address_regression,
))


def test_property():
    result = run(["property", REGRESSION_PROPERTY_ID, "--json"])
    if result.returncode != 0:
        if is_network_outage(result.stderr):
            print(f"[SKIP] homes.co.nz upstream unavailable: {result.stderr.strip()[:200]}")
            raise SystemExit(0)
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    if not isinstance(data.get("property"), dict):
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected property{} in response")
        return False
    pid = data["property"].get("property_id")
    if pid != REGRESSION_PROPERTY_ID:
        print(f"  Expected property_id {REGRESSION_PROPERTY_ID}, got {pid}")
        return False
    return True


results.append(test(
    f"live property {REGRESSION_PROPERTY_ID} returns property.property_id",
    test_property,
))


def test_nearby():
    result = run(["nearby", REGRESSION_PROPERTY_ID, "--radius", "100", "--limit", "10", "--json"])
    if result.returncode != 0:
        if is_network_outage(result.stderr):
            print(f"[SKIP] homes.co.nz upstream unavailable: {result.stderr.strip()[:200]}")
            raise SystemExit(0)
        print(f"  stderr: {result.stderr[:200]}")
        return False
    data = json.loads(result.stdout)
    comps = data.get("comparables")
    if not isinstance(comps, list):
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected comparables[] in nearby response")
        return False
    if any(c.get("distance_m") is None or c["distance_m"] > 100 for c in comps):
        print(f"  Expected all comparables within 100m with known distance, got {[c.get('distance_m') for c in comps]}")
        return False
    return True


results.append(test(f"live nearby {REGRESSION_PROPERTY_ID} returns within-radius comparables[]", test_nearby))


def make_suburb_test(name_or_id: str, expected_suburb_id: int):
    def _test():
        result = run(["suburb", name_or_id, "--json"])
        if result.returncode != 0:
            if is_network_outage(result.stderr):
                print(f"[SKIP] homes.co.nz upstream unavailable: {result.stderr.strip()[:200]}")
                raise SystemExit(0)
            print(f"  stderr: {result.stderr[:200]}")
            return False
        data = json.loads(result.stdout)
        sub = data.get("suburb")
        if not isinstance(sub, dict):
            print(f"  stdout: {result.stdout[:200]}")
            print("  Expected suburb{} in response")
            return False
        got_id = sub.get("suburb_id")
        if got_id != expected_suburb_id:
            print(f"  Expected suburb_id {expected_suburb_id}, got {got_id}")
            return False
        if not sub.get("title"):
            print("  Missing suburb title")
            return False
        latest = data.get("latest_median_estimate") or {}
        if latest.get("estimate") is None:
            print("  Missing latest_median_estimate.estimate")
            return False
        rent = data.get("median_rent_estimate") or {}
        if rent.get("estimate") is None:
            print("  Missing median_rent_estimate.estimate")
            return False
        return True
    return _test


for suburb_name, suburb_id in SUBURB_TESTS:
    results.append(test(
        f"live suburb '{suburb_name}' returns suburb_id={suburb_id} with estimate and rent",
        make_suburb_test(suburb_name, suburb_id),
    ))

if all(results):
    print("[PASS] live smoke assertions completed")
    sys.exit(0)
else:
    print(f"{results.count(False)} test(s) failed.")
    sys.exit(1)
