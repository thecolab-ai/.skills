#!/usr/bin/env python3
"""Deterministic repository contract test for geonet-nz."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402


def _load_cli():
    spec = importlib.util.spec_from_file_location("geonet_nz_cli_contract", SKILL_DIR / "scripts" / "cli.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _call_expect_exit(fn) -> tuple[int | None, str, str, Exception | None]:
    out = io.StringIO()
    err = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            fn()
        return None, out.getvalue(), err.getvalue(), None
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        return code, out.getvalue(), err.getvalue(), None
    except Exception as exc:
        return None, out.getvalue(), err.getvalue(), exc


def _run_cli_contracts() -> tuple[int, list[str]]:
    cli = _load_cli()
    assertions = 0
    errors: list[str] = []

    def check(cond: bool, msg: str) -> None:
        nonlocal assertions
        assertions += 1
        if not cond:
            errors.append(msg)

    # 1. Human rendering with magnitude=None and depth_km=None (must not crash)
    #    plus neighbouring valid numeric values including 0.0.
    null_quakes_payload = {
        "kind": "quakes",
        "quakes": [
            {
                "public_id": "2026p000001",
                "magnitude": None,
                "depth_km": None,
                "mmi": 2,
                "locality": "Near Wellington",
                "time": "2026-07-22T00:00:00Z",
            },
            {
                "public_id": "2026p000002",
                "magnitude": 0.0,
                "depth_km": 0.0,
                "mmi": 1,
                "locality": "Near Taupo",
                "time": "2026-07-22T00:01:00Z",
            },
            {
                "public_id": "2026p000003",
                "magnitude": 4.2,
                "depth_km": 12.5,
                "mmi": 3,
                "locality": "Near Napier",
                "time": "2026-07-22T00:02:00Z",
            },
        ],
    }
    code, stdout, _stderr, exc = _call_expect_exit(lambda: cli.out(null_quakes_payload, False))
    check(exc is None and code is None, f"out(quakes) crashed on None magnitude: {type(exc).__name__ if exc else code}: {exc}")
    check("2026p000001 M-" in stdout or "2026p000001 M(n/a)" in stdout or "2026p000001 n/a" in stdout, f"out(quakes) missing fallback for None magnitude: {stdout!r}")
    check("2026p000002 M0.0 " in stdout, f"out(quakes) did not format 0.0 magnitude cleanly: {stdout!r}")
    check("2026p000003 M4.2 " in stdout, f"out(quakes) did not format 4.2 magnitude cleanly: {stdout!r}")

    null_quake_payload = {
        "kind": "quake",
        "public_id": "2026p000001",
        "quakes": null_quakes_payload["quakes"],
    }
    code, stdout, _stderr, exc = _call_expect_exit(lambda: cli.out(null_quake_payload, False))
    check(exc is None and code is None, f"out(quake) crashed on None magnitude: {type(exc).__name__ if exc else code}: {exc}")
    check("Nonekm" not in stdout, f"out(quake) printed 'Nonekm' for None depth: {stdout!r}")
    check("M0.0 depth 0.0km" in stdout, f"out(quake) did not format 0.0 mag/depth cleanly: {stdout!r}")
    check("M4.2 depth 12.5km" in stdout, f"out(quake) did not format 4.2/12.5 cleanly: {stdout!r}")

    orig_fetch = cli.nzfetch.fetch_json
    orig_argv = list(sys.argv)

    def run_cli(argv: list[str]):
        sys.argv = ["cli.py", *argv]
        return _call_expect_exit(cli.main)

    try:
        # 2. Negative and zero --limit rejected with exit 2; positive --limit works cleanly
        sample_quakes = {
            "type": "FeatureCollection",
            "features": [
                {"properties": {"publicID": "q1", "quality": "best", "magnitude": 3.1, "depth": 10.0, "mmi": 3, "locality": "A", "time": "t1"}, "geometry": {"coordinates": [174.0, -41.0]}},
                {"properties": {"publicID": "q2", "quality": "best", "magnitude": 4.2, "depth": 12.0, "mmi": 4, "locality": "B", "time": "t2"}, "geometry": {"coordinates": [175.0, -42.0]}},
                {"properties": {"publicID": "q3", "quality": "best", "magnitude": 5.3, "depth": 15.0, "mmi": 5, "locality": "C", "time": "t3"}, "geometry": {"coordinates": [176.0, -43.0]}},
            ],
        }
        sample_news = {"total": 3, "feed": [{"title": "n1"}, {"title": "n2"}, {"title": "n3"}]}

        fetch_calls: list[tuple[str, dict]] = []

        def fake_fetch_limits(url: str, **kw):
            fetch_calls.append((url, kw))
            if "news/geonet" in url:
                return sample_news
            return sample_quakes

        cli.nzfetch.fetch_json = fake_fetch_limits

        for bad_args in (
            ["quakes", "--limit", "-1", "--json"],
            ["quakes", "--limit", "0", "--json"],
            ["news", "--limit", "-1", "--json"],
            ["news", "--limit", "0", "--json"],
            ["quakes", "--min-mag", "nan", "--json"],
            ["quakes", "--min-mag", "inf", "--json"],
        ):
            before = len(fetch_calls)
            code, _out, _err, exc = run_cli(bad_args)
            check(exc is None and code == 2, f"{bad_args} expected exit 2, got code={code} exc={exc}")
            check(len(fetch_calls) == before, f"{bad_args} made unexpected network call before validation")

        # Neighbouring valid positive --limit
        code, stdout, _err, exc = run_cli(["quakes", "--limit", "2", "--json"])
        check(exc is None and code is None, f"quakes --limit 2 failed: code={code} exc={exc}")
        if exc is None and code is None:
            parsed = json.loads(stdout)
            check([q["public_id"] for q in parsed["quakes"]] == ["q1", "q2"], f"quakes --limit 2 wrong rows: {parsed}")

        code, stdout, _err, exc = run_cli(["news", "--limit", "1", "--json"])
        check(exc is None and code is None, f"news --limit 1 failed: code={code} exc={exc}")
        if exc is None and code is None:
            parsed = json.loads(stdout)
            check([i["title"] for i in parsed["items"]] == ["n1"], f"news --limit 1 wrong items: {parsed}")

        # 3. URL path traversal / slashes / empty IDs rejected in quake and tilde-latest
        fetch_calls.clear()
        for bad_args in (
            ["quake", "../volcano/val", "--json"],
            ["quake", "2026p1/evil", "--json"],
            ["quake", "2026p1?foo=bar", "--json"],
            ["quake", "", "--json"],
            ["tilde-latest", "coastal", "../evil", "--json"],
            ["tilde-latest", "coastal", "WLGT/bad", "--json"],
            ["tilde-latest", "coastal", "", "--json"],
            ["tilde-latest", "coastal", "WLGT", "--name", "../bad", "--json"],
            ["tilde-latest", "coastal", "WLGT", "--name", "", "--json"],
        ):
            before = len(fetch_calls)
            code, _out, _err, exc = run_cli(bad_args)
            check(exc is None and code in (2, 7), f"{bad_args} expected exit 2 or 7, got code={code} exc={exc}")
            check(len(fetch_calls) == before, f"{bad_args} made network call for invalid/traversal ID: {fetch_calls[before:]}")

        # Neighbouring valid quake ID
        fetch_calls.clear()
        cli.nzfetch.fetch_json = lambda url, **kw: (fetch_calls.append((url, kw)), {"type": "FeatureCollection", "features": [sample_quakes["features"][0]]})[1]
        code, stdout, _err, exc = run_cli(["quake", "2026p123456", "--json"])
        check(exc is None and code is None, f"valid quake ID failed: code={code} exc={exc}")
        check(bool(fetch_calls) and fetch_calls[0][0] == "https://api.geonet.org.nz/quake/2026p123456", f"unexpected quake URL: {fetch_calls}")
        check(bool(fetch_calls) and "api.geonet.org.nz" in tuple(fetch_calls[0][1].get("allowed_hosts") or ()), f"get() did not pass allowed_hosts: {fetch_calls}")

        # Neighbouring valid Tilde domain/station/name
        valid_tilde_summary = {
            "domain": {
                "dart": {
                    "stations": {
                        "NZIA": {
                            "station": "NZIA",
                            "stationLocality": "Hikurangi",
                            "latitude": -39.0,
                            "longitude": 178.0,
                            "sensorCodes": {
                                "40": {
                                    "names": {
                                        "water-height": {
                                            "methods": {
                                                "15m": {
                                                    "aspects": {
                                                        "nil": {"latestRecord": "2026-07-22T00:00:00Z"}
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            },
                        }
                    }
                }
            }
        }
        fetch_calls.clear()

        def fake_tilde_valid(url: str, **kw):
            fetch_calls.append((url, kw))
            if "dataSummary/" in url:
                return valid_tilde_summary
            return [{"data": [{"val": 0.0, "ts": "2026-07-22T00:00:00Z"}]}]

        cli.nzfetch.fetch_json = fake_tilde_valid
        code, stdout, _err, exc = run_cli(["tilde-latest", "dart", "NZIA", "--name", "water-height", "--window", "6h", "--json"])
        check(exc is None and code is None, f"valid tilde-latest failed: code={code} exc={exc}")
        check(len(fetch_calls) == 2 and fetch_calls[1][0] == "https://tilde.geonet.org.nz/v4/data/dart/NZIA/water-height/40/15m/nil/latest/6h", f"unexpected tilde URL: {fetch_calls}")
        check(bool(fetch_calls) and "tilde.geonet.org.nz" in tuple(fetch_calls[0][1].get("allowed_hosts") or ()), f"tilde_get() did not pass allowed_hosts: {fetch_calls}")

        # Upstream traversal segment in Tilde dataSummary rejected before data fetch
        evil_tilde_summary = {
            "domain": {
                "coastal": {
                    "stations": {
                        "WLGT": {
                            "station": "WLGT",
                            "sensorCodes": {
                                "40/../x": {
                                    "names": {
                                        "water-height": {
                                            "methods": {
                                                "15s": {
                                                    "aspects": {
                                                        "nil": {"latestRecord": "2026-07-22T00:00:00Z"}
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            },
                        }
                    }
                }
            }
        }
        fetch_calls.clear()
        cli.nzfetch.fetch_json = lambda url, **kw: (fetch_calls.append((url, kw)), evil_tilde_summary)[1]
        code, _out, _err, exc = run_cli(["tilde-latest", "coastal", "WLGT", "--json"])
        check(exc is None and code in (2, 6, 7), f"upstream traversal segment expected exit 2/6/7, got code={code} exc={exc}")
        check(len(fetch_calls) == 1, f"upstream traversal still fetched data URL: {fetch_calls}")

        # Upstream benign special character in Tilde aspect is percent-encoded (safe="")
        special_tilde_summary = {
            "domain": {
                "coastal": {
                    "stations": {
                        "WLGT": {
                            "station": "WLGT",
                            "sensorCodes": {
                                "40": {
                                    "names": {
                                        "water-height": {
                                            "methods": {
                                                "15s": {
                                                    "aspects": {
                                                        "CO2+H2O": {"latestRecord": "2026-07-22T00:00:00Z"}
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            },
                        }
                    }
                }
            }
        }
        fetch_calls.clear()

        def fake_tilde_special(url: str, **kw):
            fetch_calls.append((url, kw))
            if "dataSummary/" in url:
                return special_tilde_summary
            return [{"data": [{"val": 1.25, "ts": "2026-07-22T00:00:00Z"}]}]

        cli.nzfetch.fetch_json = fake_tilde_special
        code, _out, _err, exc = run_cli(["tilde-latest", "coastal", "WLGT", "--json"])
        check(exc is None and code is None, f"tilde-latest with escapable aspect failed: code={code} exc={exc}")
        check(len(fetch_calls) == 2 and "CO2%2BH2O" in fetch_calls[1][0], f"tilde-latest did not percent-encode aspect: {fetch_calls}")

        # 4. Consistent exit codes across get() and tilde_get()
        def _raise(exc_obj):
            def _fn(url: str, **kw):
                raise exc_obj
            return _fn

        exit_cases = [
            ("Blocked", cli.nzfetch.Blocked("403 forbidden"), 4),
            ("RateLimited", cli.nzfetch.RateLimited("429 limited", retry_after="5"), 4),
            ("FetchError 503", cli.nzfetch.FetchError("HTTP 503 from https://api.geonet.org.nz/quake"), 5),
            ("FetchError invalid JSON", cli.nzfetch.FetchError("invalid JSON from https://api.geonet.org.nz/quake: Expecting value"), 6),
            ("FetchError off-host", cli.nzfetch.FetchError("outbound URL host is not in the declared allowlist: 'evil.test'"), 7),
        ]
        for label, exc_obj, expected_code in exit_cases:
            cli.nzfetch.fetch_json = _raise(exc_obj)
            for caller_label, fn in (("get", lambda: cli.get("quake")), ("tilde_get", lambda: cli.tilde_get("dataSummary/"))):
                code, _out, _err, exc = _call_expect_exit(fn)
                check(exc is None and code == expected_code, f"{caller_label}() on {label}: expected exit {expected_code}, got code={code} exc={exc}")

        # 5. Non-finite numbers (NaN/Inf) and schema errors rejected with exit 6; allow_nan=False
        cli.nzfetch.fetch_json = lambda url, **kw: {
            "type": "FeatureCollection",
            "features": [
                {"properties": {"publicID": "q1", "quality": "best", "magnitude": float("nan"), "depth": 10.0, "mmi": 3, "locality": "A", "time": "t1"}, "geometry": {"coordinates": [174.0, -41.0]}}
            ],
        }
        code, _out, _err, exc = run_cli(["quakes", "--json"])
        check(exc is None and code == 6, f"quakes with NaN magnitude expected exit 6, got code={code} exc={exc}")

        cli.nzfetch.fetch_json = lambda url, **kw: {"type": "FeatureCollection", "features": "not-a-list"}
        code, _out, _err, exc = run_cli(["quakes", "--json"])
        check(exc is None and code == 6, f"quakes with malformed features expected exit 6, got code={code} exc={exc}")

        cli.nzfetch.fetch_json = lambda url, **kw: {"total": 1, "feed": "not-a-list"}
        code, _out, _err, exc = run_cli(["news", "--json"])
        check(exc is None and code == 6, f"news with malformed feed expected exit 6, got code={code} exc={exc}")

        code, _out, _err, exc = _call_expect_exit(lambda: cli.out({"kind": "quakes", "quakes": [{"magnitude": float("inf")}]}, True))
        check(exc is None and code == 6, f"out(json) with Infinity expected exit 6, got code={code} exc={exc}")

        code, _out, _err, exc = _call_expect_exit(lambda: cli.tilde_series_summary([{"val": float("nan"), "ts": "a"}]))
        check(exc is None and code == 6, f"tilde_series_summary with NaN expected exit 6, got code={code} exc={exc}")

        # Bool values must not be treated as numeric readings
        stats = cli.tilde_series_summary([{"val": True, "ts": "a"}, {"val": 0.0, "ts": "b"}])
        check(stats == {"latest_value": 0.0, "latest_time": "b", "window_min": 0.0, "window_max": 0.0, "observations": 1}, f"tilde_series_summary mishandled bool/0.0: {stats}")
    finally:
        cli.nzfetch.fetch_json = orig_fetch
        sys.argv = orig_argv

    return assertions, errors


def main() -> int:
    result = audit_skill(SKILL_DIR)
    extra_assertions, extra_errors = _run_cli_contracts()
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + extra_assertions
    result["checks"].append("cli_contract")
    result["errors"].extend(extra_errors)
    spec = importlib.util.spec_from_file_location("geonet_nz_withdrawn_tests", SKILL_DIR / "tests" / "test_withdrawn.py")
    assert spec and spec.loader
    withdrawn = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(withdrawn)
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromModule(withdrawn))
    result["fixture_assertions"] += outcome.testsRun
    result["checks"].append("withdrawn_quakes")
    result["errors"].extend(f"{case.id()}: {trace.strip().splitlines()[-1]}" for case, trace in outcome.failures + outcome.errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
