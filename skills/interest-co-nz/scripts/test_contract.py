#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import importlib.util
import sys
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    cli_path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("interest_co_nz_contract_cli", cli_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_missing_table_fails_closed() -> None:
    cli = _load_cli()
    for bad_html in (
        "<html><body><h1>Temporarily unavailable</h1></body></html>",
        '<table id="interest_financial_datatable"><tr><th>Institution</th><th>Product</th><th>1 year</th></tr></table>',
    ):
        with mock.patch.object(cli, "fetch", return_value=bad_html):
            try:
                cli.parse_rows()
            except SystemExit as exc:
                assert exc.code == 6, f"expected exit 6, got {exc.code}"
            else:
                raise AssertionError(f"parse_rows failed open on: {bad_html!r}")


def test_num_rejects_footnotes_accepts_rates() -> None:
    cli = _load_cli()
    for bad in ("", "-", "N/A", "See note 1", "[2]", "(3)", "n/a (1)", "18 months = 5.89", "Call 0800 123 456"):
        assert cli.num(bad) is None, f"num({bad!r}) returned {cli.num(bad)!r}, expected None"
    for good, expected in (
        ("6.54", 6.54),
        ("6.49%", 6.49),
        ("6.49%*", 6.49),
        ("6.49 (1)", 6.49),
        ("5.25% p.a.", 5.25),
    ):
        assert cli.num(good) == expected, f"num({good!r}) returned {cli.num(good)!r}, expected {expected}"


def test_header_mapped_columns() -> None:
    cli = _load_cli()
    reordered_html = """
    <table id="interest_financial_datatable">
      <tr>
        <th>Institution</th>
        <th>Product</th>
        <th>2 years</th>
        <th>Variable floating</th>
        <th>6 months</th>
      </tr>
      <tr>
        <td><img title="ANZ"></td>
        <td>Special</td>
        <td>5.35%</td>
        <td>6.54</td>
        <td>4.79%*</td>
      </tr>
      <tr>
        <td></td>
        <td>Standard</td>
        <td>See note 1</td>
        <td>6.64</td>
        <td>[2]</td>
      </tr>
    </table>
    """
    with mock.patch.object(cli, "fetch", return_value=reordered_html):
        rows = cli.parse_rows()
    assert len(rows) == 2, f"expected 2 rows, got {len(rows)}"
    assert rows[0]["institution"] == "ANZ"
    assert rows[0]["rates"]["2_years"] == 5.35, f"wrong 2_years mapping: {rows[0]['rates']}"
    assert rows[0]["rates"]["variable_floating"] == 6.54, f"wrong floating mapping: {rows[0]['rates']}"
    assert rows[0]["rates"]["6_months"] == 4.79, f"wrong 6_months mapping: {rows[0]['rates']}"
    assert rows[0]["rates"]["1_year"] is None
    assert rows[1]["rates"]["2_years"] is None, f"footnote parsed as rate: {rows[1]['rates']}"
    assert rows[1]["rates"]["6_months"] is None, f"footnote parsed as rate: {rows[1]['rates']}"
    assert rows[1]["rates"]["variable_floating"] == 6.64


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    test_missing_table_fails_closed()
    test_num_rejects_footnotes_accepts_rates()
    test_header_mapped_columns()
    print("[PASS] contract interest-co-nz table fail-closed, footnote filtering, and header mapping")
    raise SystemExit(0)
