#!/usr/bin/env python3
"""Fixture, contract, and live smoke checks for data-govt-nz.

Live checks skip cleanly on WAF/bot-wall blocks (exit 4) or network outages
(exit 5 / timeout) while hard-failing on schema, parser, or CLI errors.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")
NETWORK_MARKERS = (
    "network error",
    "upstream unavailable",
    "unavailable after",
    "blocked after",
    "bot-challenge",
    "incapsula",
    "rate_limited",
    "rate-limited",
    "timed out",
    "timeout",
    "http 403",
    "http 406",
    "http 429",
    "http 451",
    "http 5",
    "urlopen error",
    "name or service not known",
    "temporary failure",
)


def run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        text=True,
        capture_output=True,
        timeout=45,
        check=False,
    )


def is_blocked_or_outage(result: subprocess.CompletedProcess[str]) -> bool:
    if result.returncode == 4:
        return True
    if result.returncode == 5:
        text = f"{result.stderr}\n{result.stdout}".lower()
        return any(marker in text for marker in NETWORK_MARKERS)
    return False


def fixture_check() -> bool:
    try:
        spec = importlib.util.spec_from_file_location("data_govt_cli", CLI)
        assert spec is not None and spec.loader is not None
        cli = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cli
        spec.loader.exec_module(cli)
        row = cli.norm_pkg(
            {
                "id": "abc",
                "title": "Water data",
                "organization": {"title": "Council"},
                "resources": [{"url": "https://catalogue.data.govt.nz/data.csv", "format": "CSV"}],
            }
        )
        assert row["id"] == "abc" and row["organization"] == "Council" and row["resource_count"] == 1
        null_row = cli.norm_pkg(
            {
                "id": "null-1",
                "name": "null-ds",
                "title": "Null fields",
                "notes": None,
                "metadata_modified": None,
                "organization": None,
                "resources": None,
            }
        )
        assert null_row["notes"] is None and null_row["resource_count"] == 0
        print("[PASS] fixture CKAN package normalization")
        return True
    except Exception as exc:
        print("[FAIL] fixture CKAN package normalization", exc)
        return False


def contract_checks() -> bool:
    ok = True
    help_res = run(["--help"])
    if help_res.returncode == 0 and "usage:" in (help_res.stdout + help_res.stderr).lower():
        print("[PASS] contract --help exits 0")
    else:
        print("[FAIL] contract --help exits 0", help_res.stderr.strip() or help_res.stdout.strip())
        ok = False

    neg_res = run(["orgs", "--limit", "-1", "--json"])
    if neg_res.returncode == 2 and "Traceback" not in neg_res.stderr:
        print("[PASS] contract negative --limit rejected with exit 2")
    else:
        print("[FAIL] contract negative --limit rejected with exit 2", f"exit={neg_res.returncode} {neg_res.stderr.strip()}")
        ok = False
    return ok


def live_check(name: str, args: list[str], validator) -> str:
    try:
        result = run(args)
    except subprocess.TimeoutExpired:
        print(f"[SKIP] live {name}: network error: timed out")
        return "SKIP"
    if result.returncode != 0:
        detail = (result.stderr.strip() or result.stdout.strip())[:240]
        if is_blocked_or_outage(result):
            print(f"[SKIP] live {name}: {detail}")
            return "SKIP"
        print(f"[FAIL] live {name}: exit={result.returncode} {detail}")
        return "FAIL"
    try:
        data = json.loads(result.stdout)
        validator(data)
    except Exception as exc:
        print(f"[FAIL] live {name}: {exc}")
        return "FAIL"
    print(f"[PASS] live {name}")
    return "PASS"


def main() -> int:
    ok = [fixture_check(), contract_checks()]
    if not all(ok):
        return 1

    def validate_search(data: dict) -> None:
        assert data["count"] > 0 and data["datasets"]

    def validate_orgs(data: dict) -> None:
        assert len(data["organisations"]) >= 3

    live_results = [
        live_check("search water", ["search", "water", "--limit", "2", "--json"], validate_search),
        live_check("orgs", ["orgs", "--limit", "3", "--json"], validate_orgs),
    ]
    if "FAIL" in live_results:
        return 1
    if "SKIP" not in live_results:
        print("[PASS] live smoke assertions completed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
