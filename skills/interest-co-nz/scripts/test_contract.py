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


HEADER = "<tr><th>Institution</th><th>Product</th><th>Variable floating</th><th>6 months</th><th>1 year</th><th>2 years</th></tr>"


def _table(body: str, header: str = HEADER) -> str:
    return f'<html><body><table id="interest_financial_datatable">{header}{body}</table></body></html>'


def _parse(cli, page: str):
    """Return (exit_code, rows) for a fetched page, without touching the network."""
    with mock.patch.object(cli, "fetch", return_value=page):
        try:
            return 0, cli.parse_rows()
        except SystemExit as exc:
            return exc.code, None


def test_review_401_probe_rows() -> None:
    """Every probe row from the #401 review, plus nearby valid inputs, kept offline."""
    cli = _load_cli()
    # Rows 1-4: fail closed with exit 6.
    for label, page in (
        ("challenge page", "<html><body><h1>Just a moment...</h1></body></html>"),
        ("header only", _table("")),
        ("no recognised terms", _table("<tr><td>ANZ</td><td>Std</td><td>6.64</td></tr>",
                                       "<tr><th>Foo</th><th>Bar</th><th>Baz</th></tr>")),
        ("every rate dash", _table("<tr><td>ANZ</td><td>Std</td><td>-</td><td>-</td><td>-</td><td>-</td></tr>")),
    ):
        rc, rows = _parse(cli, page)
        assert rc == 6, f"{label}: expected exit 6, got {rc} rows={rows!r}"

    # Row 5: realistic table with img-title bank, blank-bank continuation and colspan special line.
    rc, rows = _parse(cli, _table(
        '<tr><td><a href="/anz"><img title="ANZ"></a></td><td>Special</td><td>6.54</td><td>4.79</td><td>4.99</td><td>4.89</td></tr>'
        '<tr><td colspan="6">18 months = 4.79</td></tr>'
        '<tr><td></td><td>Standard</td><td>6.64</td><td>6.29</td><td>5.89</td><td>5.69</td></tr>'
    ))
    assert rc == 0 and len(rows) == 2, (rc, rows)
    assert rows[0]["institution"] == "ANZ" and rows[0]["url"] == "/anz"
    assert rows[0]["special_lines"] == ["18 months = 4.79"], rows[0]
    assert rows[1]["institution"] == "ANZ" and rows[1]["product"] == "Standard"
    assert rows[1]["rates"]["1_year"] == 5.89 and rows[1]["rates"]["variable_floating"] == 6.64

    # Row 6: reordered columns are mapped by header.
    rc, rows = _parse(cli, _table(
        "<tr><td>BNZ</td><td>Classic</td><td>4.99</td><td>6.39</td><td>5.29</td><td>5.49</td><td>4.89</td></tr>",
        "<tr><th>Institution</th><th>Product</th><th>1 year</th><th>Floating</th><th>5 years</th>"
        "<th>6 months</th><th>2 years</th></tr>",
    ))
    assert rc == 0, rc
    assert rows[0]["rates"]["1_year"] == 4.99 and rows[0]["rates"]["variable_floating"] == 6.39, rows[0]
    assert rows[0]["rates"]["5_years"] == 5.29 and rows[0]["rates"]["6_months"] == 5.49, rows[0]

    # Row 7: <td> header row starting with "Institution".
    rc, rows = _parse(cli, _table(
        "<tr><td>ASB</td><td>Std</td><td>6.69</td><td>5.39</td></tr>",
        "<tr><td>Institution</td><td>Product</td><td>Floating</td><td>1 year</td></tr>",
    ))
    assert rc == 0 and rows[0]["rates"]["1_year"] == 5.39, (rc, rows)

    # Row 8: abbreviated headers.
    rc, rows = _parse(cli, _table(
        "<tr><td>Kiwibank</td><td>Std</td><td>6.65</td><td>5.59</td><td>5.29</td><td>5.19</td></tr>",
        "<tr><th>Institution</th><th>Product</th><th>Floating</th><th>6 mths</th><th>1 yr</th><th>2 yrs</th></tr>",
    ))
    assert rc == 0, rc
    assert (rows[0]["rates"]["6_months"], rows[0]["rates"]["1_year"], rows[0]["rates"]["2_years"]) == (5.59, 5.29, 5.19)

    # Rows 9-13 at the num() level: footnote markers keep the rate; non-rates are None.
    for good, expected in (
        ("4.99*", 4.99), ("4.85 †", 4.85), ("6.64%", 6.64), ("6.49 (1)", 6.49),
        ("5.25%p.a.", 5.25), ("4.99¹", 4.99),
        ("4.99 *1", 4.99),  # row 11
        ("4.99*2", 4.99), ("5.19% †3", 5.19), ("6.1 [4]", 6.1),  # nearby valid inputs
    ):
        assert cli.num(good) == expected, f"num({good!r}) -> {cli.num(good)!r}, expected {expected}"
    for bad in ("See note 1", "[2]", "Call 0800 123 456", "1e999", "4.99 1 2", "* 4.99"):
        assert cli.num(bad) is None, f"num({bad!r}) -> {cli.num(bad)!r}, expected None"

    # Row 10 (the blocker) plus nearby inline-markup variants, end to end through the HTML parser.
    rc, rows = _parse(cli, _table(
        "<tr><td>Westpac</td><td>Special<sup>2</sup></td><td>6.59<sub>a</sub></td>"
        "<td>5.49 <sup><a href='#n1'>1</a></sup></td><td>4.99<sup>1</sup></td><td>4.89*<sup>12</sup></td></tr>",
        "<tr><th>Institution</th><th>Product</th><th>Variable floating</th><th>6 months</th>"
        "<th>1 year<sup>3</sup></th><th>2 years</th></tr>",
    ))
    assert rc == 0, rc
    r = rows[0]
    assert r["rates"]["1_year"] == 4.99, f"<sup> footnote dropped the 1-year rate: {r}"
    assert r["rates"]["6_months"] == 5.49, r
    assert r["rates"]["variable_floating"] == 6.59, r
    assert r["rates"]["2_years"] == 4.89, r
    assert r["product"] == "Special", r
    assert r["raw_values"]["1_year"] == "4.99 1", r  # raw keeps the marker for transparency
    # A cell that is only a footnote marker must not become a rate.
    rc, rows = _parse(cli, _table(
        "<tr><td>TSB</td><td>Std</td><td><sup>1</sup></td><td>-<sup>2</sup></td><td>5.09</td><td>4.95</td></tr>"
    ))
    assert rc == 0 and rows[0]["rates"]["variable_floating"] is None and rows[0]["rates"]["6_months"] is None, rows
    assert rows[0]["rates"]["1_year"] == 5.09


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    test_missing_table_fails_closed()
    test_num_rejects_footnotes_accepts_rates()
    test_header_mapped_columns()
    test_review_401_probe_rows()
    print("[PASS] contract interest-co-nz table fail-closed, footnote filtering, and header mapping")
    raise SystemExit(0)
