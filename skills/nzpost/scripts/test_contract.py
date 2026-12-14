#!/usr/bin/env python3
"""Deterministic repository contract test for nzpost."""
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
    spec = importlib.util.spec_from_file_location("nzpost_cli_contract", SKILL_DIR / "scripts" / "cli.py")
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

    # 1. cmd_track must dedupe AFTER normalisation (case/whitespace) and match API refs case-insensitively
    fetched_refs: list[list[str]] = []
    orig_fetch_multi = cli.fetch_tracking_multi

    def fake_fetch_multi(refs, timeout=15):
        fetched_refs.append(list(refs))
        return {
            "success": True,
            "status_code": 1,
            "results": [
                {
                    "tracking_reference": "ea123456789nz",  # lowercase from API
                    "tracking_events": [
                        {"date_time": "2026-07-01T01:00:00Z", "status": "Delivered", "description": "Delivered"}
                    ],
                }
            ],
        }

    cli.fetch_tracking_multi = fake_fetch_multi
    out, err = io.StringIO(), io.StringIO()
    try:
        args = cli.build_parser().parse_args(["track", " ea123456789nz ", "EA123456789NZ", "--json"])
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                cli.cmd_track(args)
            check(fetched_refs == [["EA123456789NZ"]],
                  f"cmd_track did not dedupe after normalisation: fetched {fetched_refs!r}")
            payload = json.loads(out.getvalue())
            check(len(payload.get("parcels") or []) == 1 and payload["parcels"][0]["status"] == "Delivered",
                  f"case-insensitive tracking_reference match failed: {payload}")
        except SystemExit as exc:
            check(False, f"cmd_track failed on mixed-case dedup/lookup (exit {exc.code}): {err.getvalue().strip()}")
    finally:
        cli.fetch_tracking_multi = orig_fetch_multi

    # 2. locations must fail closed on error JSON and on {"locations": null}
    orig_http_get = cli._http_get
    for bad_body in (
        '{"success": false, "error": "upstream failure"}',
        '{"message": "Bad Request"}',
        '{"locations": null}',
        '[]',
    ):
        cli._http_get = lambda url, headers, timeout=15, b=bad_body: b
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                try:
                    cli.fetch_locations_by_coords(-36.85, 174.76, 5)
                    check(False, f"fetch_locations_by_coords did not fail closed on {bad_body}")
                except SystemExit as exc:
                    check(exc.code != 0, f"fetch_locations_by_coords exited 0 on {bad_body}")
                except TypeError as exc:
                    check(False, f"fetch_locations_by_coords raised TypeError on {bad_body}: {exc}")
        finally:
            cli._http_get = orig_http_get

    # Neighbouring valid input: genuine empty {"locations": []} succeeds cleanly
    cli._http_get = lambda url, headers, timeout=15: '{"locations": []}'
    try:
        check(cli.fetch_locations_by_coords(-36.85, 174.76, 5) == [], "valid empty locations failed")
    finally:
        cli._http_get = orig_http_get

    # 3. --limit <= 0 must be rejected for locations and address
    for argv in (
        ["locations", "--keyword", "Auckland", "--limit", "0"],
        ["locations", "--keyword", "Auckland", "--limit", "-3"],
        ["address", "Papakura", "--limit", "0"],
        ["address", "Papakura", "--limit", "-1"],
    ):
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                cli.build_parser().parse_args(argv)
            check(False, f"invalid --limit accepted for {argv}")
        except SystemExit as exc:
            check(exc.code == 2, f"expected exit 2 for {argv}, got {exc.code}")

    # 4. geocode_near must surface upstream network/block error rather than silently swallowing it
    orig_fetch_json = cli.nzfetch.fetch_json
    cli.nzfetch.fetch_json = lambda *a, **kw: (_ for _ in ()).throw(cli.nzfetch.Blocked("blocked 403"))
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            try:
                cli.geocode_near("Auckland")
                check(False, "geocode_near did not fail on Blocked")
            except SystemExit as exc:
                check(exc.code != 0 and "network error" in err.getvalue().lower(),
                      f"geocode_near swallowed upstream block cause: {err.getvalue().strip()!r}")
    finally:
        cli.nzfetch.fetch_json = orig_fetch_json

    # 5. SKILL.md documents the {"parcels": [...]} wrapper
    skill_md = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    check("parcels" in skill_md and '{"parcels"' in skill_md,
          "SKILL.md does not document the {\"parcels\": [...]} JSON wrapper")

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
