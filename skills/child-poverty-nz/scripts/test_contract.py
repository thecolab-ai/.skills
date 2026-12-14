#!/usr/bin/env python3
"""Deterministic repository contract test and parser fixture checks for child-poverty-nz."""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import sys
import zipfile
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("child_poverty_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def make_fixture_zip() -> zipfile.ZipFile:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("cp-national-datafile-csv.csv", (FIXTURES / "child-poverty-national.csv").read_text(encoding="utf-8"))
        zf.writestr("cp-reg-eth-dis-datafile.csv", (FIXTURES / "child-poverty-reg-eth-dis.csv").read_text(encoding="utf-8"))
    return zipfile.ZipFile(io.BytesIO(buf.getvalue()))


def assert_exits(fn, label: str, *, expected_code: int | None = None) -> SystemExit:
    try:
        fn()
    except SystemExit as exc:
        assert exc.code != 0, f"{label}: expected non-zero exit"
        if expected_code is not None:
            assert exc.code == expected_code, f"{label}: expected exit {expected_code}, got {exc.code}"
        return exc
    raise AssertionError(f"{label}: expected SystemExit")


def fixture_checks() -> None:
    cat_html = (FIXTURES / "catalogue-page.html").read_text(encoding="utf-8")
    original_read = cli.read_url_text
    original_load_zip = cli.load_zip

    # 1. Catalogue parsing extracts CPRA release ZIP from pageViewData
    cli.read_url_text = lambda url, timeout=60: cat_html
    try:
        releases = cli.catalogue_releases()
        assert len(releases) == 1 and releases[0]["year"] == "2025"
        assert releases[0]["url"].startswith("https://www.stats.govt.nz/")
    finally:
        cli.read_url_text = original_read

    # 2. national --year 2015 and breakdown --year 2019 must filter historical rows
    #    from the latest release instead of failing with "no release found for 2015/2019".
    cli.read_url_text = lambda url, timeout=60: cat_html
    cli.load_zip = lambda url: make_fixture_zip()
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.cmd_national(argparse.Namespace(measure="MEASA", year="2015", from_year=None, to_year=None, json=True))
        nat = json.loads(buf.getvalue())
        assert nat["year_range"] == [2015, 2015]
        assert nat["observations"][0]["proportion_percent"] == 14.2
        assert nat["release_year"] == "2025"

        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            cli.cmd_breakdown(argparse.Namespace(measure="MEASA", by="region", year="2019", json=True))
        brk = json.loads(buf2.getvalue())
        assert brk["year"] == 2019
        assert brk["breakdown"][0]["code"] == "REGC02"
        assert brk["breakdown"][0]["proportion_percent"] == 13.1

        # 3. Non-numeric --year fails cleanly with SystemExit (not uncaught ValueError)
        assert_exits(
            lambda: cli.cmd_national(argparse.Namespace(measure="MEASA", year="abc", from_year=None, to_year=None, json=True)),
            "non-numeric --year on national",
            expected_code=2,
        )
        assert_exits(
            lambda: cli.cmd_breakdown(argparse.Namespace(measure="MEASA", by="region", year="abc", json=True)),
            "non-numeric --year on breakdown",
            expected_code=2,
        )
    finally:
        cli.read_url_text = original_read
        cli.load_zip = original_load_zip

    # 4. Schema-drifted CSV (missing required MsCode/Year columns) fails closed (not KeyError)
    bad_buf = io.BytesIO()
    with zipfile.ZipFile(bad_buf, "w") as zf:
        zf.writestr("cp-national-datafile-csv.csv", "WrongCol,Other\n1,2\n")
    bad_zf = zipfile.ZipFile(io.BytesIO(bad_buf.getvalue()))
    assert_exits(lambda: cli.national_rows(bad_zf), "missing required columns in national CSV", expected_code=6)

    # 5. Off-host release URL is rejected before fetching
    assert_exits(lambda: cli.load_zip("https://evil.example/fake.zip"), "off-host release ZIP rejected")

    # 6. Non-finite numeric values (NaN, Inf, -Inf) fail closed with exit 6
    #    instead of emitting nonstandard JSON like {"estimate": NaN}.
    for bad_val in ("NaN", "nan", "Inf", "-Inf", "Infinity", "-Infinity"):
        assert_exits(
            lambda v=bad_val: cli.as_float(v),
            f"non-finite as_float({bad_val!r})",
            expected_code=6,
        )

    def make_nonfinite_zip(csv_body: str) -> zipfile.ZipFile:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("cp-national-datafile-csv.csv", csv_body)
        return zipfile.ZipFile(io.BytesIO(buf.getvalue()))

    nan_csv = "MsCode,Year,EstCode,Estimate,SE,LowerCIB,UpperCIB,Flag\nMEASA,2025,A_Proportion,NaN,0.6,11.4,13.8,\n"
    inf_ci_csv = "MsCode,Year,EstCode,Estimate,SE,LowerCIB,UpperCIB,Flag\nMEASA,2025,A_Proportion,12.6,0.6,Inf,13.8,\n"
    cli.read_url_text = lambda url, timeout=60: cat_html
    try:
        cli.load_zip = lambda url: make_nonfinite_zip(nan_csv)
        assert_exits(
            lambda: cli.cmd_national(argparse.Namespace(measure="MEASA", year="2025", from_year=None, to_year=None, json=True)),
            "NaN Estimate in national CSV",
            expected_code=6,
        )
        cli.load_zip = lambda url: make_nonfinite_zip(inf_ci_csv)
        assert_exits(
            lambda: cli.cmd_national(argparse.Namespace(measure="MEASA", year="2025", from_year=None, to_year=None, json=True)),
            "Inf LowerCIB in national CSV",
            expected_code=6,
        )
    finally:
        cli.read_url_text = original_read
        cli.load_zip = original_load_zip


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
