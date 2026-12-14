#!/usr/bin/env python3
"""Deterministic repository contract test and fixture checks for nz-angel-investment."""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
FIXTURES = SKILL_DIR / "tests" / "fixtures"
CLI_PATH = Path(__file__).with_name("cli.py")
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402
import nzfetch  # noqa: E402
from skill_metadata import load_skill, split_csv  # noqa: E402

spec = importlib.util.spec_from_file_location("nz_angel_investment_contract_cli", CLI_PATH)
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def assert_raises(exc_type: type[BaseException], fn, label: str) -> BaseException:
    try:
        fn()
    except exc_type as exc:
        return exc
    raise AssertionError(f"{label}: expected {exc_type.__name__}")


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI_PATH), *args],
        text=True,
        capture_output=True,
        timeout=15,
        check=False,
    )


def test_ycf_get_human_output() -> None:
    proc = run_cli("ycf", "get", "2025")
    assert proc.returncode == 0, f"ycf get 2025 failed: {proc.stderr}"
    assert proc.stderr == "", f"unexpected stderr: {proc.stderr!r}"
    out = proc.stdout
    assert "0 record(s)" not in out, f"ycf get human output dropped record: {out!r}"
    for expected in (
        "Young Company Finance - Autumn 2026",
        "2025",
        "Calendar year 2025",
        "166",
        "754",
        "47",
        "curated",
        "NZGCP-YCF-Autumn-2026.pdf",
    ):
        assert expected in out, f"missing {expected!r} in ycf get human output:\n{out}"

    # Source-discovery-only release (empty metrics dict) still renders fields cleanly.
    proc_2024 = run_cli("ycf", "get", "2024")
    assert proc_2024.returncode == 0, f"ycf get 2024 failed: {proc_2024.stderr}"
    assert "0 record(s)" not in proc_2024.stdout
    assert "Young Company Finance - Autumn 2025" in proc_2024.stdout
    assert "source_discovery_only" in proc_2024.stdout
    assert "NZGCP-YCF-Autumn-2025.pdf" in proc_2024.stdout

    # Alias lookup works identically in human mode.
    proc_alias = run_cli("ycf", "get", "autumn-2026")
    assert proc_alias.returncode == 0
    assert proc_alias.stdout == proc.stdout

    # Neighbouring valid list command human output still reports record count and items.
    proc_list = run_cli("ycf", "list")
    assert proc_list.returncode == 0
    assert "4 record(s)" in proc_list.stdout
    assert "Young Company Finance - Autumn 2026 (2025)" in proc_list.stdout


def test_infer_period() -> None:
    cases = [
        ("Young Company Finance - Autumn 2026", "2025"),
        ("Young Company Finance - Autumn 2025", "2024"),
        ("Young Company Finance - Autumn 2023", "2022"),
        ("Young Company Finance - Spring 2025", "2025-H1"),
        ("Young Company Finance - Spring 2024", "2024-H1"),
        ("Young Company Finance - Spring 2023", "2023-H1"),
        ("Young Company Finance 2023", "2023"),
        ("Young Company Finance", None),
    ]
    for title, expected in cases:
        actual = cli.infer_period(title)
        assert actual == expected, f"infer_period({title!r}) = {actual!r}, expected {expected!r}"


def test_emit_error_streams_and_codes() -> None:
    # Code 1 (not_found) JSON error must go to stderr, not stdout.
    proc = run_cli("ycf", "get", "not-a-period", "--json")
    assert proc.returncode == 1, f"expected exit code 1, got {proc.returncode}"
    assert proc.stdout == "", f"JSON error leaked to stdout: {proc.stdout!r}"
    payload = json.loads(proc.stderr)
    assert payload["error"] == "not_found"
    assert "not-a-period" in payload["message"]

    # Code 1 plain-text error must also go to stderr.
    proc_human = run_cli("ycf", "get", "not-a-period")
    assert proc_human.returncode == 1
    assert proc_human.stdout == ""
    assert "not-a-period" in proc_human.stderr

    # Code 2 (upstream_unavailable) JSON error must also go to stderr.
    for code, err_kind in ((1, "invalid_request"), (2, "upstream_unavailable")):
        out_buf = io.StringIO()
        err_buf = io.StringIO()
        args = argparse.Namespace(json=True)
        with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
            exc = assert_raises(
                SystemExit,
                lambda c=code, k=err_kind: cli.emit_error(k, "sample failure", args, c),
                f"emit_error code={code}",
            )
        assert exc.code == code
        assert out_buf.getvalue() == "", f"emit_error(code={code}) wrote to stdout: {out_buf.getvalue()!r}"
        parsed = json.loads(err_buf.getvalue())
        assert parsed == {"error": err_kind, "message": "sample failure"}

    # Invalid timeout fails closed with exit code 1 on stderr.
    proc_bad_timeout = run_cli("investors", "--timeout", "0", "--json")
    assert proc_bad_timeout.returncode == 1
    assert proc_bad_timeout.stdout == ""
    bad_timeout_payload = json.loads(proc_bad_timeout.stderr)
    assert bad_timeout_payload["error"] == "invalid_request"


def test_allowed_hosts_and_strict_json() -> None:
    declared_hosts = set(split_csv(load_skill(SKILL_DIR).metadata.get("thecolab.allowed_domains", "")))
    assert declared_hosts == {"nz.dealroom.co", "www.angelassociation.co.nz", "www.nzgcp.co.nz"}

    seen: list[dict] = []
    original_fetch_bytes = nzfetch.fetch_bytes

    def fake_fetch_bytes(url: str, **kwargs):
        seen.append({"url": url, **kwargs})
        return b'{"ok": true}', "application/json", url

    nzfetch.fetch_bytes = fake_fetch_bytes
    try:
        cli.fetch_text(cli.NZGCP_REPORTS_URL, timeout=5)
        cli.fetch_json(cli.AANZ_PUBLICATIONS_REST, timeout=5)
    finally:
        nzfetch.fetch_bytes = original_fetch_bytes

    assert len(seen) == 2
    for call in seen:
        allowed = call.get("allowed_hosts")
        assert allowed is not None, f"nzfetch call omitted allowed_hosts: {call}"
        assert set(allowed) == declared_hosts, f"allowed_hosts {set(allowed)!r} != {declared_hosts!r}"
    assert seen[0].get("expect_json") is False, f"fetch_text should set expect_json=False, got {seen[0]}"
    assert seen[1].get("expect_json") is True, f"fetch_json should set expect_json=True, got {seen[1]}"

    # Unmocked allowlist enforcement rejects disallowed hosts offline before any network I/O.
    exc = assert_raises(
        cli.UpstreamUnavailable,
        lambda: cli.fetch_bytes("https://evil.example/blocked", timeout=5),
        "disallowed host must fail closed",
    )
    assert "allowlist" in str(exc).lower()

    # Non-finite JSON from upstream must fail closed.
    for bad_body in (b'{"v": NaN}', b'{"v": Infinity}', b'{"v": 1e500}'):
        nzfetch.fetch_bytes = lambda url, b=bad_body, **kw: (b, "application/json", url)
        try:
            assert_raises(
                cli.UpstreamUnavailable,
                lambda: cli.fetch_json(cli.AANZ_PUBLICATIONS_REST, timeout=5),
                f"non-finite JSON {bad_body!r}",
            )
        finally:
            nzfetch.fetch_bytes = original_fetch_bytes

    # emit() must reject non-finite floats via allow_nan=False.
    assert_raises(
        ValueError,
        lambda: cli.emit({"value": float("nan")}, argparse.Namespace(json=True)),
        "emit must reject NaN",
    )


def test_html_and_rest_fixtures() -> None:
    nzgcp_html = (FIXTURES / "nzgcp-reports.html").read_text(encoding="utf-8")
    members_html = (FIXTURES / "aanz-members-page.html").read_text(encoding="utf-8")
    investors_ajax = json.loads((FIXTURES / "aanz-investors-ajax.json").read_text(encoding="utf-8"))
    pubs_page = json.loads((FIXTURES / "aanz-publications-page.json").read_text(encoding="utf-8"))
    downloads_json = json.loads((FIXTURES / "aanz-downloads.json").read_text(encoding="utf-8"))

    orig_fetch_text = cli.fetch_text
    orig_fetch_json = cli.fetch_json
    try:
        # 1. NZGCP HTML discovery (ycf list --discover & nzgcp-reports)
        cli.fetch_text = lambda url, timeout=10: nzgcp_html
        ycf_discovered = cli.command_ycf_list(argparse.Namespace(discover=True, limit=25, timeout=5))
        periods = {r["title"]: r["period"] for r in ycf_discovered["records"]}
        assert periods["Young Company Finance - Autumn 2026"] == "2025"
        assert periods["Young Company Finance - Autumn 2023"] == "2022"
        assert periods["Young Company Finance - Spring 2023"] == "2023-H1"
        urls = [r["url"] for r in ycf_discovered["records"]]
        assert len(urls) == len(set(urls)), "duplicate URLs in ycf list --discover"

        reports_all = cli.command_nzgcp_reports(argparse.Namespace(discover=True, kind=None, limit=25, timeout=5))
        assert reports_all["warnings"] == []
        report_titles = {r["title"] for r in reports_all["records"]}
        assert "NZGCP Annual Report 2026" in report_titles
        assert "Dealroom NZ Report 2026" in report_titles
        assert "Contact NZGCP" not in report_titles

        reports_annual = cli.command_nzgcp_reports(
            argparse.Namespace(discover=True, kind="annual_report", limit=25, timeout=5)
        )
        assert reports_annual["count"] >= 1
        assert all(r["kind"] == "annual_report" for r in reports_annual["records"])

        # 2. Angel Association NZ members HTML + MyListing AJAX REST
        cli.fetch_text = lambda url, timeout=10: members_html
        cli.fetch_json = lambda url, timeout=10: dict(investors_ajax)
        assert cli.aanz_nonce(5) == "testnonce123abc"

        inv_all = cli.command_investors(argparse.Namespace(query=None, region=None, limit=25, timeout=5))
        assert inv_all["count"] == 2
        assert inv_all["found_posts"] == 2
        first = inv_all["records"][0]
        assert first["id"] == "101"
        assert first["name"] == "Harbour Angels"
        assert first["region_slugs"] == ["auckland", "waikato"]
        assert first["email"] == "team@harbour-angels.example"
        assert first["locations"][0]["address"] == "Auckland, New Zealand"

        inv_auckland = cli.command_investors(argparse.Namespace(query=None, region="Auckland", limit=25, timeout=5))
        assert [r["name"] for r in inv_auckland["records"]] == ["Harbour Angels"]

        inv_query = cli.command_investors(argparse.Namespace(query="capital", region=None, limit=25, timeout=5))
        assert [r["name"] for r in inv_query["records"]] == ["Capital Seed Network"]

        # 3. Angel Association NZ publications REST + downloads REST
        def fake_pub_json(url: str, timeout: int = 10):
            if url == cli.AANZ_PUBLICATIONS_REST:
                return pubs_page
            if url.startswith(cli.AANZ_DOWNLOAD_REST):
                return downloads_json
            raise AssertionError(f"unexpected URL: {url}")

        cli.fetch_json = fake_pub_json
        pubs = cli.command_publications(argparse.Namespace(kind=None, limit=25, timeout=5))
        assert pubs["warnings"] == []
        pub_urls = [r["url"] for r in pubs["records"]]
        assert len(pub_urls) == len(set(pub_urls)), "duplicate URLs in publications"
        assert all(not u.startswith("mailto:") for u in pub_urls)
        assert not any("/about/" in u for u in pub_urls)
        pub_titles = {r["title"] for r in pubs["records"]}
        assert "Angel Market Report 2025" in pub_titles
        assert "NZGCP YCF Autumn 2025" in pub_titles

        pubs_angel = cli.command_publications(
            argparse.Namespace(kind="angel_market_report", limit=25, timeout=5)
        )
        assert pubs_angel["count"] >= 1
        assert all(r["kind"] == "angel_market_report" for r in pubs_angel["records"])

        # 4. Fail-closed schema drift checks
        cli.fetch_text = lambda url, timeout=10: "<html><body>no nonce here</body></html>"
        assert_raises(cli.UpstreamUnavailable, lambda: cli.aanz_nonce(5), "missing nonce must fail closed")

        for bad_ajax in ([], {"html": None}, {"missing": "html"}):
            cli.fetch_json = lambda url, timeout=10, p=bad_ajax: p
            assert_raises(
                cli.UpstreamUnavailable,
                lambda: cli.fetch_investor_page(0, "nonce", 5),
                f"bad investor ajax {bad_ajax!r}",
            )

        cli.fetch_text = lambda url, timeout=10: members_html
        cli.fetch_json = lambda url, timeout=10: {"html": "", "max_num_pages": "not-an-int"}
        assert_raises(
            cli.UpstreamUnavailable,
            lambda: cli.command_investors(argparse.Namespace(query=None, region=None, limit=5, timeout=5)),
            "bad max_num_pages must fail closed as UpstreamUnavailable",
        )

        for bad_pub in ([], {"content": None}, {"content": {"rendered": None}}, {"error": "changed"}):
            cli.fetch_json = lambda url, timeout=10, p=bad_pub: p
            assert_raises(
                cli.UpstreamUnavailable,
                lambda: cli.publication_links_from_page(5),
                f"bad publications REST {bad_pub!r}",
            )

        for bad_dl in ({"not": "a-list"}, ["not-a-dict"]):
            cli.fetch_json = lambda url, timeout=10, p=bad_dl: p
            assert_raises(
                cli.UpstreamUnavailable,
                lambda: cli.download_records("Angel Market", 5),
                f"bad downloads REST {bad_dl!r}",
            )

        cli.fetch_json = lambda url, timeout=10: (_ for _ in ()).throw(cli.UpstreamUnavailable("down"))
        assert_raises(
            cli.UpstreamUnavailable,
            lambda: cli.command_publications(argparse.Namespace(kind=None, limit=10, timeout=5)),
            "all publication upstreams failing must fail closed",
        )
    finally:
        cli.fetch_text = orig_fetch_text
        cli.fetch_json = orig_fetch_json


def main() -> int:
    code = run_contract_test(SKILL_DIR)
    if code != 0:
        return code
    test_ycf_get_human_output()
    test_infer_period()
    test_emit_error_streams_and_codes()
    test_allowed_hosts_and_strict_json()
    test_html_and_rest_fixtures()
    print("[PASS] nz-angel-investment deterministic fixture and regression checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
