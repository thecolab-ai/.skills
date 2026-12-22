#!/usr/bin/env python3
"""Smoke tests for nz-grants skill.

Network-dependent checks skip cleanly when upstream public sites are blocked or unavailable.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "cli.py"

COMMUNITY_HTML_FIXTURE = """<!doctype html>
<html>
<head><title>Grants &amp; Funding &mdash; Community Matters</title></head>
<body>
  <nav>
    <a href="">Skip</a>
    <a href="https://www.communitymatters.govt.nz/">Community Matters</a>
    <a href="https://www.communitymatters.govt.nz/hapai-hapori-privacy-notice">Privacy notice</a>
    <a href="https://www.communitymatters.govt.nz/logging-into-the-grants-management-system">Login</a>
    <a href="https://www.communitymatters.govt.nz/funding-news">Funding news</a>
  </nav>
  <main>
    <p>Escaped text: &amp;lt;500&amp;gt;</p>
    <a href="https://www.communitymatters.govt.nz/community-organisations-grants-scheme">Community Organisation Grants Scheme (COGS)</a>
    <a href="https://www.communitymatters.govt.nz/lottery-fund">Lottery Fund</a>
    <a href="/crown-funds">Crown funded schemes</a>
  </main>
</body>
</html>
"""


def run(args: list[str], timeout: int = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(CLI), *args], text=True, capture_output=True, timeout=timeout)


def parse_json_output(proc: subprocess.CompletedProcess[str]) -> dict:
    text = proc.stdout.strip() or proc.stderr.strip()
    return json.loads(text)


def test_fixtures(cli) -> bool:
    row = cli.clean_class4_row({"Amount_Granted_Final": "$1,234.50", "Date_of_Accept/Decline": "2025-08-17"})
    if row.get("Amount_Granted_Final_Number") != 1234.5 or row.get("Period") != "2025-H2":
        print("[FAIL] fixture Class 4 CSV normalization", file=sys.stderr)
        return False
    print("[PASS] fixture Class 4 CSV normalization")

    # LinkTextParser: multi-chunk title with entities, no double-unescape, empty href reset
    parser = cli.LinkTextParser()
    parser.feed(COMMUNITY_HTML_FIXTURE)
    parser.close()
    if parser.title != "Grants & Funding — Community Matters":
        print(f"[FAIL] fixture LinkTextParser title: got {parser.title!r}", file=sys.stderr)
        return False
    if "&lt;500&gt;" not in parser.readable_text():
        print(f"[FAIL] fixture LinkTextParser double-unescaped text: {parser.readable_text()!r}", file=sys.stderr)
        return False
    if any(link.get("href") == "" for link in parser.links):
        print(f"[FAIL] fixture LinkTextParser leaked empty href: {parser.links!r}", file=sys.stderr)
        return False
    # Verify fetch_text passes expect_json=False so HTML pages are not flagged as JSON challenges
    captured_kw = {}
    def fake_fetch_bytes(url, **kw):
        captured_kw.update(kw)
        return COMMUNITY_HTML_FIXTURE.encode("utf-8"), "text/html", url
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes):
        funds_data = cli.command_funds(argparse.Namespace(limit=10, timeout=10, json=True))
    if captured_kw.get("expect_json") is not False:
        print(f"[FAIL] fixture fetch_text must pass expect_json=False, got {captured_kw!r}", file=sys.stderr)
        return False
    slugs = [r["slug"] for r in funds_data.get("records", [])]
    if "community-organisations-grants-scheme" not in slugs or "lottery-fund" not in slugs:
        print(f"[FAIL] fixture command_funds missing expected funds: {slugs!r}", file=sys.stderr)
        return False
    if any("logging-into" in r["source_url"] or "privacy" in r["source_url"] or "funding-news" in r["source_url"] for r in funds_data["records"]):
        print(f"[FAIL] fixture command_funds included non-fund navigation links: {funds_data['records']!r}", file=sys.stderr)
        return False
    # Fail closed on drifted/empty HTML or navigation/news-only HTML
    for label, drifted_html in (
        ("empty page", b"<html><body><p>Moved</p></body></html>"),
        (
            "funding-news nav-only page",
            b'<html><body><nav><a href="https://www.communitymatters.govt.nz/funding-news">Funding news</a>'
            b'<a href="/grant-news">Grant news</a></nav></body></html>',
        ),
    ):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(drifted_html, "text/html", cli.COMMUNITY_FUNDS_URL)):
            try:
                result = cli.command_funds(argparse.Namespace(limit=10, timeout=10, json=True))
            except (cli.UpstreamUnavailable, ValueError):
                pass
            else:
                print(f"[FAIL] fixture command_funds returned listings on {label}: {result['records']!r}", file=sys.stderr)
                return False
    test_fund_link_context_fixtures(cli)
    regressions = unittest.defaultTestLoader.loadTestsFromName("test_regressions.FundLinkRegressionTable")
    if not unittest.TextTestRunner(verbosity=0).run(regressions).wasSuccessful():
        print("[FAIL] fixture fund-link regression table", file=sys.stderr)
        return False
    # Bare slug resolves to /<slug> (not dead /funds/<slug>/)
    captured_urls = []
    def fake_fund_fetch(url, **kw):
        captured_urls.append(url)
        return COMMUNITY_HTML_FIXTURE.encode("utf-8"), "text/html", url
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake_fund_fetch):
        fund_data = cli.command_fund_get(argparse.Namespace(slug_or_url="community-organisations-grants-scheme", max_chars=2000, timeout=10, json=True))
    if captured_urls != ["https://www.communitymatters.govt.nz/community-organisations-grants-scheme"] or fund_data["source_url"] != "https://www.communitymatters.govt.nz/community-organisations-grants-scheme":
        print(f"[FAIL] fixture command_fund_get resolved wrong URL: {captured_urls!r}", file=sys.stderr)
        return False
    # Invalid --period must fail before hitting network
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=AssertionError("network called before validating --period")):
        try:
            cli.command_class4(argparse.Namespace(period="not-a-period", recipient=None, tla=None, funder=None, status=None, query=None, limit=5, timeout=10, json=True))
        except ValueError:
            pass
        else:
            print("[FAIL] fixture invalid --period did not raise ValueError", file=sys.stderr)
            return False
    print("[PASS] fixture CommunityMatters HTML parser, expect_json=False, URL resolution and fail-closed checks")
    return True


def test_fund_link_context_fixtures(cli) -> None:
    args = argparse.Namespace(limit=10, timeout=10, json=True)
    for name, body, expected in (
        ("Funding news navigation", '<nav><a href="/funding-news">Funding news</a></nav>', []),
        ("Funding news outside chrome", '<a href="/funding-news">Funding news</a>', []),
        ("Community Events Fund", '<a href="/community-events-fund">Community Events Fund</a>', ["community-events-fund"]),
        ("Lottery Community Fund", '<a href="/lottery-community">Lottery Community Fund</a>', ["lottery-community"]),
        ("Local Events Grants", '<main><a href="/local-events-grants">Local Events Grants</a></main>', ["local-events-grants"]),
        ("Arts Fellowship", '<a href="/arts-fellowship">Arts Fellowship</a>', ["arts-fellowship"]),
        ("Grant events navigation", '<nav><a href="/grant-events">Grant events</a></nav>', []),
        ("grant events listings in main, matched by slug or title",
         '<main><a href="/grant-events">Calendar</a><a href="/opportunities">Upcoming grant events</a></main>', []),
        ("real fund alongside nested navigation, header and footer",
         '<header><div><a href="/archive-fund">Archive Fund</a></div></header>'
         '<nav><nav><a href="/grant-events">Grant events</a></nav><a href="/archive-scheme">Archive Scheme</a></nav>'
         '<main><a href="/heritage-scheme">Local <em>Heritage</em> Scheme</a></main>'
         '<footer><a href="/footer-fund">Footer Fund</a></footer>', ["heritage-scheme"]),
        ("news in an actual fund name",
         '<main><a href="/community-news-and-media-fund">Community News and Media Fund</a></main>',
         ["community-news-and-media-fund"]),
        ("events at the end of an actual fund name",
         '<a href="/support-fund-for-community-events">Support Fund for Community Events</a>',
         ["support-fund-for-community-events"]),
    ):
        with patch.object(cli, "fetch_text", return_value=body):
            try:
                result = cli.command_funds(args)
            except cli.UpstreamUnavailable:
                assert not expected, (name, expected)
            else:
                actual = [row["slug"] for row in result["records"]]
                assert actual == expected, (name, actual, expected)



def main() -> int:
    spec = importlib.util.spec_from_file_location("nz_grants_cli", CLI)
    cli = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)
    if not test_fixtures(cli):
        return 1

    help_proc = run(["--help"], timeout=20)
    if help_proc.returncode != 0 or "class4" not in help_proc.stdout or "funds" not in help_proc.stdout:
        print(help_proc.stdout)
        print(help_proc.stderr, file=sys.stderr)
        print("FAIL: --help did not expose expected commands", file=sys.stderr)
        return 1

    class4 = run(["class4", "--period", "2024-H2", "--limit", "1", "--json"], timeout=180)
    if class4.returncode in (4, 5):
        data = parse_json_output(class4)
        if data.get("error") in ("upstream_unavailable", "blocked"):
            print("SKIP: Class 4 upstream unavailable: " + data.get("message", ""))
        else:
            print(class4.stderr, file=sys.stderr)
            return 1
    elif class4.returncode != 0:
        print(class4.stdout)
        print(class4.stderr, file=sys.stderr)
        return 1
    else:
        data = json.loads(class4.stdout)
        assert data["kind"] == "class4_grants"
        assert "matched" in data and "totals" in data and "records" in data
        assert data["totals"]["granted"] > 0 and data["totals"]["requested"] > 0, data["totals"]
        print(f"[PASS] live class4 returned {data['returned']} of {data['matched']} matching rows")

    funds = run(["funds", "--limit", "3", "--json"], timeout=60)
    if funds.returncode in (4, 5):
        data = parse_json_output(funds)
        if data.get("error") in ("upstream_unavailable", "blocked"):
            print("SKIP: CommunityMatters upstream unavailable: " + data.get("message", ""))
            return 0
        print(funds.stderr, file=sys.stderr)
        return 1
    if funds.returncode != 0:
        print(funds.stdout)
        print(funds.stderr, file=sys.stderr)
        return 1
    data = json.loads(funds.stdout)
    assert data["kind"] == "fund_opportunities"
    assert isinstance(data["records"], list) and len(data["records"]) >= 1
    print(f"[PASS] live funds returned {data['count']} opportunities")
    return 0


if __name__ == "__main__":
    sys.exit(main())
