#!/usr/bin/env python3
"""Deterministic repository contract test and parser fixture checks for class4-grants-nz."""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402
import nzfetch  # noqa: E402

spec = importlib.util.spec_from_file_location("class4_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def assert_exits(fn, label: str) -> SystemExit:
    try:
        fn()
    except SystemExit as exc:
        assert exc.code != 0, f"{label}: expected non-zero exit"
        return exc
    raise AssertionError(f"{label}: expected SystemExit")


def fixture_checks() -> None:
    csv_bytes = (FIXTURES / "grants-sample.csv").read_bytes()
    dia_html = (FIXTURES / "dia-societies.html").read_text(encoding="utf-8")

    # 1. CSV parsing + whitespace-trimmed year matching + Organisation_Name fallback in recipients
    seen_csv: list[dict] = []
    orig_fetch_bytes = nzfetch.fetch_bytes
    nzfetch.fetch_bytes = lambda url, **kwargs: (seen_csv.append({"url": url, **kwargs}) or (csv_bytes, "text/csv", url))
    try:
        rows = list(cli.csv_rows())
        assert len(rows) == 3
        allowed = seen_csv[0].get("allowed_hosts")
        assert allowed and "catalogue.data.govt.nz" in allowed, f"missing allowed_hosts: {allowed!r}"

        # Whitespace around year ' 2024 ' must match --year 2024
        args_2024 = argparse.Namespace(year=2024, status="Accepted", society=None, recipient=None, category=None, region=None, tla=None, query=None)
        matched = [r for r in rows if cli.matches(r, args_2024)]
        assert len(matched) == 1 and matched[0]["Organisation_Name"] == "Auckland Youth Club"

        # cmd_recipients must fall back to Organisation_Name when Final_Organisation_Name is blank
        buf = io.StringIO()
        rec_args = argparse.Namespace(
            year=2024, status=None, society=None, recipient=None, category=None,
            region=None, tla=None, query=None, limit=10, sort="granted", json=True,
        )
        with contextlib.redirect_stdout(buf):
            cli.cmd_recipients(rec_args)
        rec_out = json.loads(buf.getvalue())
        names = [r["name"] for r in rec_out["records"]]
        assert "Auckland Youth Club" in names, f"missing Organisation_Name fallback: {names!r}"
        assert "Unknown" not in names, f"blank Final_Organisation_Name lumped into Unknown: {names!r}"
    finally:
        nzfetch.fetch_bytes = orig_fetch_bytes

    # 1b. Whitespace-only Final_Organisation_Name must also fall back to Organisation_Name
    ws_csv = (
        "Year_of_Accept/Decline,Status,Society_Name,Final_Organisation_Name,Organisation_Name,"
        "Amount_Requested_Final,Amount_Granted_Final,Amount_Refunded_Clean,Category_1,Category_2,"
        "Territorial_Local_Authority,Region\n"
        '2024,Accepted,Fixture Gaming Trust,"   ",Wellington Rowing Club,"$3,000.00","$2,500.00",$0.00,'
        "Sport,Rowing,Wellington City,Wellington\n"
    ).encode("utf-8")
    nzfetch.fetch_bytes = lambda url, **kwargs: (ws_csv, "text/csv", url)
    try:
        buf = io.StringIO()
        rec_args = argparse.Namespace(
            year=2024, status=None, society=None, recipient=None, category=None,
            region=None, tla=None, query=None, limit=10, sort="granted", json=True,
        )
        with contextlib.redirect_stdout(buf):
            cli.cmd_recipients(rec_args)
        ws_out = json.loads(buf.getvalue())
        ws_names = [r["name"] for r in ws_out["records"]]
        assert ws_names == ["Wellington Rowing Club"], (
            f"whitespace-only Final_Organisation_Name bypassed fallback: {ws_names!r}"
        )

        ws_rows = list(cli.csv_rows())
        rec_filter_args = argparse.Namespace(
            year=2024, status=None, society=None, recipient="Wellington Rowing", category=None,
            region=None, tla=None, query=None,
        )
        assert len([r for r in ws_rows if cli.matches(r, rec_filter_args)]) == 1, (
            "whitespace-only Final_Organisation_Name bypassed Organisation_Name fallback in matches()"
        )
    finally:
        nzfetch.fetch_bytes = orig_fetch_bytes

    # 2. HTML block page or schema-drifted CSV fails closed (never silent empty match)
    for bad_body, ct, desc in (
        (b"<!DOCTYPE html><html><body>Incapsula incident</body></html>", "text/html", "HTML challenge in CSV"),
        (b"WrongCol,Other\n1,2\n", "text/csv", "missing required CSV columns"),
    ):
        nzfetch.fetch_bytes = lambda url, b=bad_body, c=ct, **kwargs: (b, c, url)
        try:
            assert_exits(lambda: list(cli.csv_rows()), desc)
        finally:
            nzfetch.fetch_bytes = orig_fetch_bytes

    # 3. society-websites uses nzfetch with allowed_hosts, unescapes HTML entities, and fails closed on empty markup
    seen_text: list[dict] = []
    orig_fetch_text = nzfetch.fetch_text
    nzfetch.fetch_text = lambda url, **kwargs: (seen_text.append({"url": url, **kwargs}) or dia_html)
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.cmd_society_websites(argparse.Namespace(limit=10, json=True))
        soc = json.loads(buf.getvalue())
        assert len(seen_text) == 1
        assert seen_text[0].get("allowed_hosts") and "www.dia.govt.nz" in seen_text[0]["allowed_hosts"]
        assert soc["count"] == 2
        assert soc["records"][0]["name"] == "Fixture Community & Gaming Trust", f"HTML entity not unescaped: {soc['records'][0]}"
        assert soc["records"][0]["url"] == "https://example.org/?a=1&b=2", f"href entity not unescaped: {soc['records'][0]}"
    finally:
        nzfetch.fetch_text = orig_fetch_text

    nzfetch.fetch_text = lambda url, **kwargs: "<html><body><p>Empty page</p></body></html>"
    try:
        assert_exits(lambda: cli.cmd_society_websites(argparse.Namespace(limit=10, json=True)), "empty society HTML fails closed")
    finally:
        nzfetch.fetch_text = orig_fetch_text

    # 4. ckan() fails closed on non-dict JSON instead of crashing with AttributeError
    orig_fetch_json = cli.fetch_json
    cli.fetch_json = lambda url, timeout=30: []
    try:
        assert_exits(lambda: cli.ckan("package_show", {"id": "class-4-grants-data"}), "non-dict CKAN JSON fails closed")
    finally:
        cli.fetch_json = orig_fetch_json


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
