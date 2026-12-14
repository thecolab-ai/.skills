#!/usr/bin/env python3
"""Deterministic repository contract test for nzbn-register."""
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
    spec = importlib.util.spec_from_file_location("nzbn_register_cli_contract", SKILL_DIR / "scripts" / "cli.py")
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

    # 1. previousEntityNames as list of dicts (and strings) must render in human lookup without TypeError
    entity_dicts = cli.simplify_entity(
        {
            "nzbn": "9429000000001",
            "entityName": "Current Name Limited",
            "entityStatusDescription": "Registered",
            "previousEntityNames": [
                {"name": "Former Name Limited", "startDate": "2010-01-01"},
                "Earlier Name Ltd",
            ],
        },
        detail=True,
    )
    check(entity_dicts["previous_entity_names"] == ["Former Name Limited", "Earlier Name Ltd"],
          f"previous_entity_names normalisation failed: {entity_dicts['previous_entity_names']!r}")
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            cli.emit({"elapsed_ms": 10, "entity": entity_dicts}, as_json=False)
        check("Former Name Limited; Earlier Name Ltd" in out.getvalue(),
              f"human lookup output missing previous names: {out.getvalue()!r}")
    except TypeError as exc:
        check(False, f"human lookup crashed on dict previousEntityNames: {exc}")

    # 2. nzbn_path must pass allowed_hosts={"www.nzbn.govt.nz"} and expect_json=True, and fail closed on empty body
    captured: list[dict] = []
    orig_fetch = cli.nzfetch.fetch_bytes

    def fake_fetch_empty(url, **kwargs):
        captured.append(kwargs)
        return b"", "application/json", url

    cli.nzfetch.fetch_bytes = fake_fetch_empty
    try:
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                cli.nzbn_path("entities?search-term=test")
            check(False, "nzbn_path did not fail closed on empty response body")
        except SystemExit as exc:
            check(exc.code != 0, f"nzbn_path exited {exc.code} on empty body")
    finally:
        cli.nzfetch.fetch_bytes = orig_fetch

    check(len(captured) == 1, "nzbn_path did not call nzfetch.fetch_bytes")
    if captured:
        check(set(captured[0].get("allowed_hosts") or ()) == {"www.nzbn.govt.nz"},
              f"nzbn_path missing allowed_hosts: {captured[0].get('allowed_hosts')!r}")
        check(captured[0].get("expect_json") is True,
              f"nzbn_path missing expect_json=True: {captured[0].get('expect_json')!r}")

    # 3. cmd_search must fail closed on non-dict or missing-items payloads (never silent exit 0 entities: [])
    orig_nzbn_path = cli.nzbn_path
    for bad_payload in (None, [], {"unexpected": True}, {"items": "bad"}):
        cli.nzbn_path = lambda _uri, p=bad_payload: p
        err = io.StringIO()
        out = io.StringIO()
        try:
            args = cli.build_parser().parse_args(["search", "demo", "--json"])
            try:
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    cli.cmd_search(args)
                check(False, f"cmd_search silently succeeded on bad payload {bad_payload!r}: {out.getvalue()[:120]}")
            except SystemExit as exc:
                check(exc.code != 0, f"cmd_search exited 0 on bad payload {bad_payload!r}")
        finally:
            cli.nzbn_path = orig_nzbn_path

    # 4. Neighbouring valid input: genuine empty search {"items": [], "totalItems": 0} succeeds cleanly
    cli.nzbn_path = lambda _uri: {"items": [], "totalItems": 0, "page": 0, "pageSize": 10}
    out = io.StringIO()
    try:
        args = cli.build_parser().parse_args(["search", "zzzznonexistent", "--json"])
        with contextlib.redirect_stdout(out):
            cli.cmd_search(args)
        parsed = json.loads(out.getvalue())
        check(parsed["entities"] == [] and parsed["total_items"] == 0, f"valid empty search failed: {parsed}")
    except SystemExit as exc:
        check(False, f"valid empty search failed with exit {exc.code}")
    finally:
        cli.nzbn_path = orig_nzbn_path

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
