#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    cli_path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("msd_benefits_contract_cli", cli_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_as_int_rejects_non_finite() -> None:
    cli = _load_cli()
    assert cli.as_int("1,234") == 1234
    assert cli.as_int("inf") is None
    assert cli.as_int("-inf") is None
    assert cli.as_int("nan") is None
    assert cli.as_int(float("inf")) is None


def test_fetch_csv_rows_validates_headers_and_allowed_hosts() -> None:
    cli = _load_cli()
    url = cli.DATASETS["national"]["url"]
    good_csv = b"Quarter,Benefit_Group,Count\nDec_19,Jobseeker Support,100\n"
    with mock.patch.object(cli.nzfetch, "fetch_bytes", return_value=(good_csv, "text/csv", url)) as mocked:
        rows, final = cli.fetch_csv_rows(url)
    assert len(rows) == 1 and final == url
    assert "www.msd.govt.nz" in mocked.call_args.kwargs.get("allowed_hosts", ())

    for bad_body in (b"<html><body>Error</body></html>", b"Wrong,Headers\n1,2\n"):
        with mock.patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad_body, "text/html", url)):
            try:
                cli.fetch_csv_rows(url)
            except SystemExit as exc:
                assert exc.code == 6, f"expected exit 6 for bad CSV/HTML, got {exc.code}"
            else:
                raise AssertionError(f"fetch_csv_rows failed open on {bad_body!r}")


def test_missing_quarter_does_not_redownload_csv() -> None:
    cli = _load_cli()
    url = cli.DATASETS["national"]["url"]
    sample_csv = b"Quarter,Benefit_Group,Gender,Ethnicity,Age_Group,Count\nDec_19,Jobseeker Support,Female,NZ European,25-29,100\n"
    with mock.patch.object(cli.nzfetch, "fetch_bytes", return_value=(sample_csv, "text/csv", url)) as mocked:
        try:
            cli.cmd_main_benefits(
                SimpleNamespace(quarter="Sep_99", group=None, gender=False, ethnicity=False, age=False, json=True)
            )
        except SystemExit as exc:
            assert exc.code == 2, f"expected exit 2 for unknown quarter, got {exc.code}"
        else:
            raise AssertionError("cmd_main_benefits did not fail on unknown quarter")
    assert mocked.call_count == 1, f"CSV downloaded {mocked.call_count} times on missing quarter (expected 1)"


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    test_as_int_rejects_non_finite()
    test_fetch_csv_rows_validates_headers_and_allowed_hosts()
    test_missing_quarter_does_not_redownload_csv()
    print("[PASS] contract msd-benefits-nz non-finite ints, CSV validation, and single-download quarter errors")
    raise SystemExit(0)
