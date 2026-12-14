#!/usr/bin/env python3
"""Deterministic repository contract and parser fixture tests for nz-ministers."""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
FIXTURES = SKILL_DIR / "tests" / "fixtures"
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import run_contract_test  # noqa: E402
from skill_metadata import load_skill, split_csv  # noqa: E402
import cli  # noqa: E402


def test_strip_tags_unescapes_entities_after_stripping_tags() -> None:
    raw = "<b>Health &amp; Children&#39;s Services &mdash; &rsquo;Budget &lt;2026&gt;&rsquo;</b>"
    cleaned = cli._strip_tags(raw)
    assert cleaned == "Health & Children's Services — ’Budget <2026>’", cleaned
    # Escaped tags in text must survive and not be stripped as HTML tags.
    assert cli._strip_tags("<span>&lt;foo&gt;&nbsp;&nbsp;&amp;&nbsp;bar</span>") == "<foo> & bar"


def test_parse_minister_roles_bounded_per_row_no_cross_row_leak() -> None:
    profile_html = (FIXTURES / "minister_profile.html").read_text(encoding="utf-8")
    roles = cli.parse_minister_roles(profile_html)
    assert [r["portfolio"] for r in roles] == [
        "Health & Safety",
        "Energy & Children's Services",
    ], roles
    assert [r["position"] for r in roles] == ["Minister", "Associate Minister"], roles
    assert roles[0]["url"] == "https://www.beehive.govt.nz/portfolio/60th-parliament/health-safety"
    assert roles[1]["url"] == "https://www.beehive.govt.nz/portfolio/60th-parliament/energy"

    # Explicit <tr> cross-row leak regression with <span> cells: row 1 missing position/archived
    # must not steal row 2's position or swallow row 2.
    span_tr_html = """
    <table>
      <tr>
        <td><span class="views-field views-field-field-portfolio"><a href="/portfolio/health">Health &amp; Safety</a></span></td>
      </tr>
      <tr>
        <td><span class="views-field views-field-field-portfolio"><a href="/portfolio/energy">Energy</a></span>
            - <span class="views-field views-field-field-position">Associate Minister</span>
            <span class="views-field views-field-field-archived"><span class="field-content"></span></span></td>
      </tr>
    </table>
    """
    span_tr_roles = cli.parse_minister_roles(span_tr_html)
    assert len(span_tr_roles) == 1, span_tr_roles
    assert span_tr_roles[0]["portfolio"] == "Energy", span_tr_roles
    assert span_tr_roles[0]["position"] == "Associate Minister", span_tr_roles

    # Neighbouring valid non-table Drupal views-row markup with an incomplete row before a valid row.
    div_html = """
    <div class="views-row">
      <span class="views-field views-field-field-portfolio"><a href="/portfolio/incomplete">Incomplete</a></span>
    </div>
    <div class="views-row">
      <span class="views-field views-field-field-portfolio"><a href="/portfolio/housing">Housing &amp; Urban</a></span>
      - <span class="views-field views-field-field-position">Minister</span>
      <span class="views-field views-field-field-archived"><span class="field-content"></span></span>
    </div>
    """
    div_roles = cli.parse_minister_roles(div_html)
    assert len(div_roles) == 1, div_roles
    assert div_roles[0]["portfolio"] == "Housing & Urban", div_roles
    assert div_roles[0]["position"] == "Minister", div_roles


def test_parse_latest_diary_resolves_relative_and_preserves_absolute_pdf_url() -> None:
    profile_html = (FIXTURES / "minister_profile.html").read_text(encoding="utf-8")
    profile = cli.parse_minister_profile(profile_html, "hon-jane-doe")
    assert profile["name"] == "Hon Jane Doe & Team 'Test'", profile
    diary = profile["latest_diary"]
    assert diary is not None
    assert diary["title"] == "Hon Jane Doe & Office 'March 2026'", diary
    assert (
        diary["pdf_url"]
        == "https://www.beehive.govt.nz/sites/default/files/2026-04/hon-jane-doe-march-2026.pdf"
    ), diary
    assert (
        profile["diary_archive_url"]
        == "https://www.beehive.govt.nz/search?f[0]=content_type_facet:ministerial_diary&f[1]=ministers:42"
    ), profile

    # Path-relative PDF href resolves against the minister page URL.
    path_rel_html = """
    <aside class="view-ministerial-diaries">
      <div class="views-field-title"><strong>April 2026</strong></div>
      <a href="files/april-2026.pdf">PDF</a>
    </aside>
    """
    rel_diary = cli.parse_latest_diary(
        path_rel_html, base_url="https://www.beehive.govt.nz/minister/hon-jane-doe"
    )
    assert rel_diary is not None
    assert (
        rel_diary["pdf_url"]
        == "https://www.beehive.govt.nz/minister/files/april-2026.pdf"
    ), rel_diary

    # Neighbouring valid absolute PDF URL remains intact.
    abs_html = """
    <aside class="view-ministerial-diaries">
      <div class="views-field-title"><strong>May 2026</strong></div>
      <a href="https://www.beehive.govt.nz/sites/default/files/may-2026.pdf">PDF</a>
    </aside>
    """
    abs_diary = cli.parse_latest_diary(abs_html)
    assert abs_diary is not None
    assert (
        abs_diary["pdf_url"]
        == "https://www.beehive.govt.nz/sites/default/files/may-2026.pdf"
    ), abs_diary

    # Article titles also decode entities while keeping escaped tags.
    articles = cli.parse_minister_articles(profile_html)
    assert len(articles) == 1, articles
    assert articles[0]["title"] == "Budget <2026> & ’Reform’", articles


def test_parse_rss_with_prolog_doctype_and_entities_and_schema_failure() -> None:
    rss_xml = (FIXTURES / "rss_feed.xml").read_text(encoding="utf-8")
    items = cli.parse_rss_items(rss_xml)
    assert len(items) == 2, items
    assert items[0]["title"] == "Budget & Health '2026'", items[0]
    assert items[0]["type"] == "release", items[0]
    assert items[1]["title"] == "Children’s & Families Speech", items[1]
    assert items[1]["type"] == "speech", items[1]

    # Malformed RSS XML must fail closed (exit 6).
    err = io.StringIO()
    with mock.patch.object(cli, "fetch_rss", return_value="<rss><broken"), contextlib.redirect_stderr(err):
        rc = cli.main(["latest", "--json"])
    assert rc == 6, (rc, err.getvalue())
    payload = json.loads(err.getvalue())
    assert payload["error"] == "schema_failure", payload


def test_open_passes_declared_allowed_hosts_and_rejects_disallowed_host() -> None:
    doc = load_skill(SKILL_DIR)
    declared = frozenset(split_csv(doc.metadata["thecolab.allowed_domains"]))
    captured: dict[str, object] = {}

    def fake_fetch_text(url: str, **kwargs: object) -> str:
        captured["url"] = url
        captured["kwargs"] = kwargs
        return "<rss><channel></channel></rss>"

    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=fake_fetch_text):
        cli._open(cli.RSS_URL, {"Accept": "application/xml"})

    kwargs = captured.get("kwargs")
    assert isinstance(kwargs, dict), captured
    allowed = kwargs.get("allowed_hosts")
    assert allowed is not None and frozenset(allowed) == declared, (allowed, declared)

    # Disallowed host must be rejected before any outbound network request.
    try:
        cli._open("https://disallowed.example/rss.xml", {})
    except cli.nzfetch.FetchError as exc:
        assert "allowlist" in str(exc).lower(), str(exc)
    else:
        raise AssertionError("expected _open() to reject off-allowlist host")


def test_skill_md_does_not_claim_portfolio_lookup_command() -> None:
    skill_md = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert "who is the Minister of <X>" not in skill_md.split("## Do not use this for", 1)[0], (
        "SKILL.md must not claim reverse portfolio lookup as a supported capability"
    )


def test_minister_and_rss_blocks_classify_as_blocked_exit_4() -> None:
    incap_html = (FIXTURES / "incapsula_blocked.html").read_text(encoding="utf-8")

    # 1. Minister without clearance cache and without --browser -> exit 4, blocked: true.
    err = io.StringIO()
    with mock.patch.object(cli, "load_clearance", return_value=None), contextlib.redirect_stderr(err):
        rc = cli.main(["minister", "hon-jane-doe", "--json"])
    assert rc == 4, (rc, err.getvalue())
    payload = json.loads(err.getvalue())
    assert payload.get("error") == "clearance_required" and payload.get("blocked") is True, payload

    # 2. Minister with cached clearance receiving Incapsula challenge HTML -> exit 4, blocked: true.
    err = io.StringIO()
    fake_clearance = {"ua": "Mozilla/5.0", "cookie": "incap_ses=1"}
    with (
        mock.patch.object(cli, "load_clearance", return_value=fake_clearance),
        mock.patch.object(cli, "_open", return_value=incap_html),
        contextlib.redirect_stderr(err),
    ):
        rc = cli.main(["minister", "hon-jane-doe", "--json"])
    assert rc == 4, (rc, err.getvalue())
    payload = json.loads(err.getvalue())
    assert payload.get("error") == "clearance_expired" and payload.get("blocked") is True, payload

    # 3. Minister with cached clearance hitting nzfetch.Blocked -> exit 4, blocked: true.
    err = io.StringIO()
    with (
        mock.patch.object(cli, "load_clearance", return_value=fake_clearance),
        mock.patch.object(cli, "_open", side_effect=cli.nzfetch.Blocked("HTTP 403")),
        contextlib.redirect_stderr(err),
    ):
        rc = cli.main(["minister", "hon-jane-doe", "--json"])
    assert rc == 4, (rc, err.getvalue())
    payload = json.loads(err.getvalue())
    assert payload.get("error") == "clearance_expired" and payload.get("blocked") is True, payload

    # 4. RSS hitting nzfetch.Blocked -> exit 4, blocked: true.
    err = io.StringIO()
    with (
        mock.patch.object(cli, "_open", side_effect=cli.nzfetch.Blocked("HTTP 403")),
        contextlib.redirect_stderr(err),
    ):
        rc = cli.main(["latest", "--json"])
    assert rc == 4, (rc, err.getvalue())
    payload = json.loads(err.getvalue())
    assert payload.get("error") == "blocked" and payload.get("blocked") is True, payload

    # 5. Common runner wrapper classifies uncached minister command as blocked (exit 4).
    completed = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "run_skill.py"), "nz-ministers", "minister", "hon-jane-doe"],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert completed.returncode == 4, (completed.returncode, completed.stdout, completed.stderr)
    envelope = json.loads(completed.stdout)
    assert envelope["ok"] is False and envelope["blocked"] is True, envelope
    assert envelope["error"]["code"] == 4, envelope

    # 6. Invalid --limit fails closed with exit 2.
    for bad in ("0", "-3"):
        res = subprocess.run(
            [sys.executable, str(SKILL_DIR / "scripts" / "cli.py"), "latest", "--limit", bad, "--json"],
            cwd=SKILL_DIR,
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert res.returncode == 2, (bad, res.returncode, res.stderr)


def run_parser_tests() -> None:
    for fn in (
        test_strip_tags_unescapes_entities_after_stripping_tags,
        test_parse_minister_roles_bounded_per_row_no_cross_row_leak,
        test_parse_latest_diary_resolves_relative_and_preserves_absolute_pdf_url,
        test_parse_rss_with_prolog_doctype_and_entities_and_schema_failure,
        test_open_passes_declared_allowed_hosts_and_rejects_disallowed_host,
        test_skill_md_does_not_claim_portfolio_lookup_command,
        test_minister_and_rss_blocks_classify_as_blocked_exit_4,
    ):
        fn()


if __name__ == "__main__":
    run_parser_tests()
    raise SystemExit(run_contract_test(SKILL_DIR))
