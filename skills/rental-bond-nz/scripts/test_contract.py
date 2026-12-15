#!/usr/bin/env python3
"""Deterministic repository contract test plus offline monthly bond CSV checks."""
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

import cli  # noqa: E402
from contract_test import run_contract_test  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
# Excerpts (header + Aug-Oct 2026 rows) of the real Tenancy Services releases,
# captured 2026-12-15. The previous "-v2.csv" monthly links returned HTTP 404.
CAPTURED = {
    cli.TENANCY_BOND_DATASETS["tla"]["url"]: "detailed-monthly-tla-tenancy-december-2026-excerpt.csv",
    cli.TENANCY_BOND_DATASETS["region"]["url"]: "detailed-monthly-region-tenancy-december-2026-excerpt.csv",
}


def run_cli(argv):
    fetched = []

    def fake_fetch_bytes(url, **_kw):
        fetched.append(url)
        if url not in CAPTURED:
            raise cli.nzfetch.FetchError(f"HTTP 404 from {url}")
        return (FIXTURES / CAPTURED[url]).read_bytes(), "text/csv", url

    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", fake_fetch_bytes), redirect_stdout(out), redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), fetched


def monthly_csv_checks():
    for scope in ("tla", "region"):
        assert "-v2.csv" not in cli.TENANCY_BOND_DATASETS[scope]["url"]
        code, out, fetched = run_cli(["bonds", "--scope", scope, "--from", "2026-08", "--json"])
        assert code == 0 and fetched == [cli.TENANCY_BOND_DATASETS[scope]["url"]], (scope, code, fetched)
        payload = json.loads(out)
        rows = [(r["time_frame"], r["location"], r["lodged_bonds"], r["median_rent"]) for r in payload["records"]]
        assert rows == [
            ("2026-08", "ALL", 13605, 595),
            ("2026-09", "ALL", 13164, 595),
            ("2026-10", "ALL", 13503, 600),
        ], (scope, rows)
        assert payload["records"][-1]["active_bonds"] == 525453
    print("[PASS] fixture monthly TLA and region bond CSVs (real excerpts)")

    code, out, _ = run_cli(["bonds", "--scope", "tla", "--area", "Auckland", "--json"])
    rows = [(r["time_frame"], r["location"], r["median_rent"]) for r in json.loads(out)["records"]]
    assert code == 0 and rows == [
        ("2026-08", "Auckland", 650),
        ("2026-09", "Auckland", 640),
        ("2026-10", "Auckland", 650),
    ], rows
    print("[PASS] fixture monthly TLA area filter (real excerpt)")


if __name__ == "__main__":
    monthly_csv_checks()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
