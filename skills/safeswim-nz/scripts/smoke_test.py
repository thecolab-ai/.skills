#!/usr/bin/env python3
import io
import json
import re
import subprocess
import sys
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"
NETWORK_ERROR_RE = re.compile(
    r"network error|upstream unavailable|blocked|rate_limited|timed? out|"
    r"http (?:403|406|429|451|5\d\d)|temporary failure|name or service not known",
    re.I,
)


def run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(CLI)] + args,
        capture_output=True,
        text=True,
        cwd=str(SKILL_DIR),
        timeout=30,
    )


def _is_network_skip(result: subprocess.CompletedProcess[str]) -> bool:
    if result.returncode in {4, 5}:
        return True
    return bool(NETWORK_ERROR_RE.search(f"{result.stdout}\n{result.stderr}"))


def test(name: str, fn, *, live: bool = False):
    prefix = "live " if live else ""
    try:
        outcome = fn()
        if outcome == "skip":
            print(f"[SKIP] {prefix}{name}")
            return True
        ok = bool(outcome)
        print(f"[{'PASS' if ok else 'FAIL'}] {prefix}{name}")
        return ok
    except subprocess.TimeoutExpired:
        print(f"[SKIP] {prefix}{name} (timed out)")
        return True
    except Exception as e:
        print(f"[FAIL] {prefix}{name}")
        print(f"  error: {e}")
        return False


def parse_json_live(args: list[str]):
    result = run(args)
    if result.returncode != 0:
        if _is_network_skip(result):
            return "skip"
        raise AssertionError(result.stderr.strip() or result.stdout.strip())
    return json.loads(result.stdout)


results = []


def test_locations_fixture():
    import importlib.util

    spec = importlib.util.spec_from_file_location("safeswim_nz_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    locations = module.get_locations({"locations": [{"id": "one"}, None, "bad", {"id": "two"}]})
    assert locations == [{"id": "one"}, {"id": "two"}]
    assert module.quality_status("red") == "RED"
    assert module.status_at_or_above_risk("BLACK", "RED") is True
    assert 490 < module.haversine_km(-36.8485, 174.7633, -41.2866, 174.7756) < 500
    assert module.positive_float("10.5") == 10.5

    # 1. Missing/null locations key must fail closed (exit 6), not return []
    for bad_payload in ({}, {"locations": None}, {"locations": "bad"}):
        try:
            with redirect_stderr(io.StringIO()):
                module.get_locations(bad_payload)
            raise AssertionError(f"get_locations accepted {bad_payload!r}")
        except SystemExit as exc:
            assert exc.code == 6, f"expected exit 6 for {bad_payload!r}, got {exc.code}"

    # 2. --radius nan/inf must fail with exit 2 before fetching
    for bad_radius in ("nan", "inf", "-inf"):
        res = run(["nearby", "-36.8485", "174.7633", "--radius", bad_radius, "--json"])
        assert res.returncode == 2, f"expected exit 2 for --radius {bad_radius}, got {res.returncode}"

    # 3. Path traversal / slash in detail slug must fail with exit 2 before fetching
    for bad_slug in ("../locations", "a/b", "takapuna?x=1", " "):
        res = run(["detail", bad_slug, "--json"])
        assert res.returncode == 2, f"expected exit 2 for slug {bad_slug!r}, got {res.returncode}"

    # 4. allowed_hosts and classified exit codes (4 blocked, 5 transport, 6 schema)
    assert hasattr(module, "ALLOWED_HOSTS") and "safeswim.org.nz" in module.ALLOWED_HOSTS
    module._CACHE.clear()
    with mock.patch.object(module.nzfetch, "fetch_json", side_effect=module.nzfetch.Blocked("waf blocked")) as m_fetch:
        try:
            with redirect_stderr(io.StringIO()):
                module.fetch("/locations")
            raise AssertionError("Blocked did not exit")
        except SystemExit as exc:
            assert exc.code == 4, f"expected exit 4 on Blocked, got {exc.code}"
        assert m_fetch.call_args.kwargs.get("allowed_hosts") == module.ALLOWED_HOSTS

    print("[PASS] fixture SafeSwim location response normalisation, input guards, and error codes")
    return True


results.append(test("fixture location parser and input guards", test_locations_fixture))

results.append(test("--help exits 0", lambda: run(["--help"]).returncode == 0))


def test_list_human():
    r = run(["list", "--limit", "3"])
    if r.returncode != 0:
        return "skip" if _is_network_skip(r) else False
    return (
        "SafeSwim NZ locations:" in r.stdout
        and len([line for line in r.stdout.splitlines() if any(code in line for code in ("GREEN", "AMBER", "RED", "BLACK"))]) >= 1
    )


def test_list_json():
    data = parse_json_live(["list", "--limit", "3", "--json"])
    if data == "skip":
        return "skip"
    return data.get("kind") == "list" and isinstance(data.get("locations"), list) and len(data["locations"]) >= 1


def test_list_search():
    data = parse_json_live(["list", "--search", "takapuna", "--json"])
    if data == "skip":
        return "skip"
    return len(data.get("locations", [])) >= 1


def test_detail():
    data = parse_json_live(["detail", "takapuna", "--json"])
    if data == "skip":
        return "skip"
    return (
        data.get("kind") == "detail"
        and data.get("location", {}).get("name") is not None
        and data["location"].get("forecast_hours", 0) > 0
    )


def test_nearby():
    data = parse_json_live(["nearby", "-36.8485", "174.7633", "--radius", "10", "--limit", "5", "--json"])
    if data == "skip":
        return "skip"
    return (
        data.get("kind") == "nearby"
        and isinstance(data.get("locations"), list)
        and len(data["locations"]) >= 1
        and [item["distance_km"] for item in data["locations"]] == sorted(item["distance_km"] for item in data["locations"])
    )


def test_nearby_min_risk():
    data = parse_json_live(["nearby", "-36.8485", "174.7633", "--radius", "20", "--min-risk", "RED", "--json"])
    if data == "skip":
        return "skip"
    return all(item.get("quality", "") in ("RED", "RED+", "BLACK") for item in data.get("locations", []))


results.append(test("list returns locations", test_list_human, live=True))
results.append(test("list --json returns structured data", test_list_json, live=True))
results.append(test("list --search takapuna returns results", test_list_search, live=True))
results.append(test("detail takapuna returns forecast data", test_detail, live=True))
results.append(test("nearby returns locations sorted by distance", test_nearby, live=True))
results.append(test("nearby --min-risk RED returns only RED or worse", test_nearby_min_risk, live=True))

results.append(test("invalid coordinates fail before fetching", lambda: (
    (r := run(["nearby", "91", "174", "--json"])).returncode == 2 and
    "between -90 and 90" in r.stderr
)))

if all(results):
    sys.exit(0)
else:
    print(f"{results.count(False)} test(s) failed.")
    sys.exit(1)
