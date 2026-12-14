#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    spec = importlib.util.spec_from_file_location("nz_lg_contract_cli", Path(__file__).with_name("cli.py"))
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_ckan_malformed_result_fails_closed() -> None:
    cli = _load_cli()
    url = "https://catalogue.data.govt.nz/api/3/action/package_search"

    # 1. CKAN success=true with null or non-dict result must raise, never coerce to {}
    for raw, label in (
        (b'{"success": true, "result": null}', "null CKAN result"),
        (b'{"success": true, "result": []}', "non-dict CKAN result"),
    ):
        with patch.object(cli, "fetch_bytes", return_value=(raw, url, "application/json")):
            try:
                cli.ckan_get("package_search", {"q": "rates"})
            except RuntimeError:
                pass
            else:
                raise AssertionError(f"ckan_get must fail closed on {label}")

    # 2. package_search result with missing/non-list results must fail closed
    with patch.object(
        cli,
        "fetch_bytes",
        return_value=(b'{"success": true, "result": {"count": 0, "results": null}}', url, "application/json"),
    ):
        try:
            cli.stats_datasets(query="rates", limit=5, timeout=5)
        except RuntimeError:
            pass
        else:
            raise AssertionError("stats_datasets must fail closed when CKAN results is not a list")

    # 3. CLI discovery must exit 6 (source schema error) on null CKAN result rather than reporting 0 datasets
    with patch.object(
        cli,
        "fetch_bytes",
        return_value=(b'{"success": true, "result": null}', url, "application/json"),
    ):
        try:
            cli.main(["datasets", "--json"])
        except SystemExit as exc:
            assert exc.code == 6, f"expected exit code 6 on null CKAN result, got {exc.code!r}"
        else:
            raise AssertionError("datasets must exit non-zero (6) on null CKAN result")


if __name__ == "__main__":
    test_ckan_malformed_result_fails_closed()
    raise SystemExit(run_contract_test(SKILL_DIR))
