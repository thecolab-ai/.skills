#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import importlib.util
import io
import sys
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    cli_path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("ird_wff_rates_cli", cli_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_page_probe_months_and_terminators() -> None:
    cli = _load_cli()
    cases = [
        ("<html><body><p>Last updated: 15 January 2026</p><a href='#'>Jump back to top</a></body></html>", "15 January 2026"),
        ("<html><body><p>Last updated: 1 June 2026</p><button>Print</button></body></html>", "1 June 2026"),
        ("<html><body><p>Last updated: 20 July 2026</p></body></html>", "20 July 2026"),
        ("<html><body><p>Last updated: 1 April 2026</p><span>Jump back</span></body></html>", "1 April 2026"),
        ("<html><body><p>Last updated: 15 July 2026</p><span>Printer friendly</span></body></html>", "15 July 2026 Printer friendly"),
        ("<html><body><p>Last updated:</p><span>Jump back</span></body></html>", None),
        ("<html><body><p>No update date</p></body></html>", None),
    ]
    for raw_html, expected in cases:
        with mock.patch.object(cli, "fetch_text", return_value=raw_html):
            res = cli.page_probe("https://www.ird.govt.nz/working-for-families", 5)
        assert res["available"] is True
        assert res["last_updated"] == expected, f"got {res['last_updated']!r}, expected {expected!r} for {raw_html!r}"


def test_failed_probes() -> None:
    cli = _load_cli()
    url = cli.SOURCES["mftc"]
    with mock.patch.object(cli, "fetch_text", return_value="<html></html>"):
        assert not cli.page_probe(url, 5)["available"]
    for exc in (cli.nzfetch.Blocked("403"), cli.nzfetch.RateLimited("429", retry_after="45"), TimeoutError()):
        with mock.patch.object(cli, "fetch_text", side_effect=exc):
            result = cli.page_probe(url, 5)
            assert not result["available"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert result["retry_after"] == "45"


def test_print_human_includes_source_checks() -> None:
    cli = _load_cli()
    payload = {
        "ok": True,
        "disclaimer": cli.DISCLAIMER,
        "data": cli.FAMILYBOOST,
        "sources": [cli.FAMILYBOOST["source"]],
        "source_checks": [
            {
                "url": cli.FAMILYBOOST["source"],
                "available": True,
                "last_updated": "15 July 2026",
                "text_sample": "FamilyBoost",
            },
            {
                "url": cli.FAMILYBOOST["eligibility_source"],
                "available": False,
                "error": "upstream_unavailable",
                "detail": "HTTP 403",
            },
        ],
    }
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cli.print_human(payload)
    out = buf.getvalue()
    assert "Source checks:" in out, f"missing Source checks section:\n{out}"
    assert "15 July 2026" in out, f"missing last_updated in human output:\n{out}"
    assert "upstream_unavailable" in out, f"missing unavailable error in human output:\n{out}"


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    test_failed_probes()
    test_page_probe_months_and_terminators()
    test_print_human_includes_source_checks()
    print("[PASS] contract ird-wff-rates-nz probe parser and human output")
    raise SystemExit(0)
