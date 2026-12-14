#!/usr/bin/env python3
"""Deterministic repository contract test for nzx."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402


def _load_cli():
    spec = importlib.util.spec_from_file_location("nzx_cli_contract", SKILL_DIR / "scripts" / "cli.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_parser_contracts() -> tuple[int, list[str]]:
    cli = _load_cli()
    assertions = 0
    errors: list[str] = []

    def check(cond: bool, msg: str) -> None:
        nonlocal assertions
        assertions += 1
        if not cond:
            errors.append(msg)

    # 1. Human renderers must not crash with AttributeError when id/code is None
    try:
        q = cli.render_quotes({"elapsed_ms": 1, "delay": "20m", "quotes": [{"code": None, "name": "Test"}]})
        i = cli.render_indices({"elapsed_ms": 1, "delay": "20m", "indices": [{"id": None, "name": "NZ50"}]})
        m = cli.render_movers({"elapsed_ms": 1, "delay": "20m", "direction": "top", "movers": [{"code": None, "name": "Test"}]})
        s = cli.render_search({"elapsed_ms": 1, "delay": "20m", "query": "t", "total_matches": 1, "results": [{"code": None, "name": "Test"}]})
        check(all(isinstance(x, str) and x for x in (q, i, m, s)), "human renderers returned empty output")
    except AttributeError as exc:
        check(False, f"human renderer crashed on None id/code: {exc}")

    # 2. Bad epochs must return None rather than crashing fromtimestamp
    for bad_epoch in (1e20, -1e20, float("inf"), float("nan")):
        try:
            d = cli.nz_date_from_epoch(bad_epoch)
            dt_s = cli.nz_datetime_from_epoch(bad_epoch)
            check(d is None and dt_s is None, f"bad epoch {bad_epoch!r} did not return None: {d!r}, {dt_s!r}")
        except (OverflowError, OSError, ValueError) as exc:
            check(False, f"bad epoch {bad_epoch!r} crashed fromtimestamp: {type(exc).__name__}: {exc}")

    # Neighbouring valid epoch
    check(cli.nz_date_from_epoch(1700000000) == "2023-11-15", f"valid epoch date wrong: {cli.nz_date_from_epoch(1700000000)!r}")

    # 3. Slash in ticker must be percent-encoded in URLs (safe="")
    captured_urls: list[str] = []
    orig_req = cli.request_json

    def capture_req(url: str, timeout: int = 20):
        captured_urls.append(url)
        return {"code": "A/B", "priceAmount": 1.0}

    cli.request_json = capture_req
    try:
        cli.fetch_quote("A/B")
        check(captured_urls and "A%2FB" in captured_urls[0] and "/A/B/" not in captured_urls[0],
              f"slash in ticker not percent-encoded: {captured_urls}")
    finally:
        cli.request_json = orig_req

    # 4. history_sources and cmd_dividends must fail closed on error dicts (not return [])
    def fake_history_error(url: str, timeout: int = 20):
        if "/instruments/by/code/" in url:
            return [{"code": "AIR", "isin": "NZAIRE0001S2", "name": "Air NZ"}]
        return {"error": "service unavailable"}

    cli.request_json = fake_history_error
    try:
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                cli.history_sources("AIR")
            check(False, "history_sources silently returned [] on error dict")
        except SystemExit as exc:
            check(exc.code != 0, "history_sources exited 0 on error dict")

        err = io.StringIO()
        out = io.StringIO()
        try:
            args = cli.build_parser().parse_args(["dividends", "AIR", "--json"])
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                cli.cmd_dividends(args)
            check(False, "cmd_dividends silently succeeded with [] on error dict")
        except SystemExit as exc:
            check(exc.code != 0, "cmd_dividends exited 0 on error dict")
    finally:
        cli.request_json = orig_req

    # 5. Neighbouring valid empty list [] for dividends succeeds cleanly
    def fake_dividends_empty(url: str, timeout: int = 20):
        if "/instruments/by/code/" in url:
            return [{"code": "AIR", "isin": "NZAIRE0001S2", "name": "Air NZ"}]
        return []

    cli.request_json = fake_dividends_empty
    out = io.StringIO()
    try:
        args = cli.build_parser().parse_args(["dividends", "AIR", "--json"])
        with contextlib.redirect_stdout(out):
            cli.cmd_dividends(args)
        parsed = json.loads(out.getvalue())
        check(parsed["upcoming"] == [] and parsed["past"] == [], f"valid empty dividends failed: {parsed}")
    finally:
        cli.request_json = orig_req

    return assertions, errors


def main() -> int:
    result = audit_skill(SKILL_DIR)
    extra_assertions, extra_errors = _run_parser_contracts()
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + extra_assertions
    result["checks"].append("parser_contract")
    result["errors"].extend(extra_errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
