#!/usr/bin/env python3
"""Deterministic repository contract test and parser fixture checks for charities-services-nz."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import sys
import types
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402
import nzfetch  # noqa: E402

spec = importlib.util.spec_from_file_location("charities_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def assert_raises(exc_type, fn, label: str) -> Exception:
    try:
        fn()
    except exc_type as exc:
        return exc
    raise AssertionError(f"{label}: expected {exc_type.__name__}")


def test_collections_rejects_xml_error_document() -> None:
    odata_error_xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<error xmlns="http://schemas.microsoft.com/ado/2007/08/dataservices/metadata">'
        '<code /><message xml:lang="en-US">Service unavailable</message>'
        '</error>'
    )
    for bad_xml, desc in (
        (odata_error_xml, "OData XML error document"),
        ("<error><message>Upstream error</message></error>", "generic XML error document"),
        ('<service xmlns="http://www.w3.org/2007/app"></service>', "service document missing workspace"),
        ('<service xmlns="http://www.w3.org/2007/app"><workspace /></service>', "service document with no collections"),
    ):
        assert_raises(cli.UpstreamUnavailable, lambda xml=bad_xml: cli.parse_collections(xml), desc)

    original_request = cli.request
    cli.request = lambda url, accept="application/xml", timeout=20: (odata_error_xml, "application/xml")
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            exc = assert_raises(
                SystemExit,
                lambda: cli.cmd_collections(types.SimpleNamespace(json=True)),
                "cmd_collections on HTTP 200 XML error document",
            )
        assert exc.code not in (0, None), f"expected non-zero exit code, got {exc.code!r}"
        assert out.getvalue() == "", f"expected no stdout on XML error doc, got {out.getvalue()!r}"
        assert "unexpected OData service document" in err.getvalue(), f"unexpected stderr: {err.getvalue()!r}"
    finally:
        cli.request = original_request


def fixture_checks() -> None:
    # 1. request() must send non-macOS UA with browser_headers=False and allowed_hosts,
    #    and must not label HTTP 404 as a transient "network error".
    seen: list[dict] = []
    original_fetch = nzfetch.fetch_bytes

    def fake_fetch(url, **kwargs):
        seen.append({"url": url, **kwargs})
        return b"{}", "application/json", url

    nzfetch.fetch_bytes = fake_fetch
    try:
        cli.request(cli.BASE + "Organisations?$top=1", accept="application/json")
    finally:
        nzfetch.fetch_bytes = original_fetch

    assert len(seen) == 1
    call = seen[0]
    assert call.get("browser_headers") is False, f"expected browser_headers=False, got {call}"
    headers = call.get("headers") or {}
    ua = headers.get("User-Agent", "")
    assert ua and "Macintosh" not in ua, f"expected non-macOS User-Agent, got {ua!r}"
    allowed = call.get("allowed_hosts")
    assert allowed and "www.odata.charities.govt.nz" in allowed, f"missing allowed_hosts: {allowed!r}"

    def fake_404(url, **kwargs):
        raise nzfetch.FetchError(f"HTTP 404 from {url}")

    nzfetch.fetch_bytes = fake_404
    try:
        exc = assert_raises(
            cli.UpstreamUnavailable,
            lambda: cli.request(cli.BASE + "Organisations?$top=1"),
            "HTTP 404 classification",
        )
        assert "network error" not in str(exc).lower(), f"HTTP 404 should not be masked as network error: {exc}"
    finally:
        nzfetch.fetch_bytes = original_fetch

    # 2. OData JSON parser: valid fixture + schema drift fails closed
    odata_text = (FIXTURES / "organisations-odata.json").read_text(encoding="utf-8")
    original_request = cli.request
    cli.request = lambda url, accept="application/json", timeout=20: (odata_text, "application/json")
    try:
        rows, meta, _ = cli.odata_get("Organisations", top=1)
        assert len(rows) == 1
        assert rows[0]["CharityRegistrationNumber"] == "CC44688"
        assert "__metadata" not in rows[0] and "Officers" not in rows[0]
        assert meta["inline_count"] == "1"
    finally:
        cli.request = original_request

    for bad_payload, desc in (
        ("[]", "non-dict OData root"),
        ('{"value": []}', "missing d envelope (schema drift)"),
        ('{"d": {"unexpected": []}}', "missing results key in d"),
    ):
        cli.request = lambda url, accept="application/json", timeout=20, payload=bad_payload: (payload, "application/json")
        try:
            assert_raises(cli.UpstreamUnavailable, lambda: cli.odata_get("Organisations", top=1), desc)
        finally:
            cli.request = original_request

    # 3. XML service document & metadata parsers fail closed and avoid XPath injection
    service_xml = (FIXTURES / "service-document.xml").read_text(encoding="utf-8")
    collections = cli.parse_collections(service_xml)
    assert {c["name"] for c in collections} == {"Activities", "Officers", "Organisations", "GrpOrgLatestReturns"}
    assert_raises(cli.UpstreamBlocked, lambda: cli.parse_collections("<html><body>Request unsuccessful. Incapsula</body></html>"), "HTML challenge in XML collections")
    assert_raises(cli.UpstreamUnavailable, lambda: cli.parse_collections("<not-xml"), "malformed XML collections")
    test_collections_rejects_xml_error_document()

    metadata_xml = (FIXTURES / "metadata.xml").read_text(encoding="utf-8")
    fields = cli.parse_metadata_fields(metadata_xml, "Organisations")
    assert any(f["name"] == "PurposeToGiveGrantsAndDonations" for f in fields)
    assert cli.parse_metadata_fields(metadata_xml, 'Org"With[Special]') == []
    assert_raises(cli.UpstreamUnavailable, lambda: cli.parse_metadata_fields("<broken", "Organisations"), "malformed XML metadata")

    # 4. CSV fallback parses fixture rows and fails closed on HTML block pages
    csv_text = (FIXTURES / "organisations-csv.csv").read_text(encoding="utf-8")
    cli.request = lambda url, accept="text/csv", timeout=60: (csv_text, "text/csv")
    try:
        rows, meta, _ = cli.csv_rows("Organisations", filter_fn=lambda r: r.get("RegistrationStatus") == "Registered", limit=5)
        assert len(rows) == 1 and rows[0]["CharityRegistrationNumber"] == "CC44688"
    finally:
        cli.request = original_request

    cli.request = lambda url, accept="text/csv", timeout=60: ("<!DOCTYPE html><html><body>Request unsuccessful</body></html>", "text/html")
    try:
        assert_raises(cli.UpstreamBlocked, lambda: cli.csv_rows("Organisations", limit=5), "HTML page in CSV fallback")
    finally:
        cli.request = original_request


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
