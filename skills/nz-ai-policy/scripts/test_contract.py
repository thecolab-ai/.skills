#!/usr/bin/env python3
"""Deterministic repository contract and parser fixture tests for nz-ai-policy."""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
FIXTURES = SKILL_DIR / "tests" / "fixtures"
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402


def test_fetch_strips_large_script_and_nav_and_passes_allowed_hosts() -> None:
    fixture_html = (FIXTURES / "policy_page.html").read_text(encoding="utf-8")
    # Pad the <script> block beyond the old pre-slice ceiling (> 12,000 bytes).
    padded = fixture_html.replace(
        "JS_LEAK_MARKER_SHOULD_NOT_APPEAR",
        "JS_LEAK_MARKER_SHOULD_NOT_APPEAR_" + ("x" * 16000),
    )
    captured: dict[str, object] = {}

    def fake_fetch_bytes(url: str, **kwargs: object) -> tuple[bytes, str, str]:
        captured["url"] = url
        captured["kwargs"] = kwargs
        return padded.encode("utf-8"), "text/html; charset=utf-8", url

    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes):
        res = cli.fetch_source(cli.SOURCE_BY_ID["privacy-ai"], max_chars=400)

    assert res["ok"] is True, res
    preview = res["preview"]
    assert "JS_LEAK_MARKER" not in preview, f"script leaked into preview: {preview!r}"
    assert "Site Menu" not in preview, f"nav leaked into preview: {preview!r}"
    # Neighbouring valid content: h1 in header, heading with 'Navigation', class='nav-note', escaped tags.
    assert "Artificial intelligence and privacy" in preview, preview
    assert "Navigation and oversight" in preview, preview
    assert "Human oversight remains required" in preview, preview
    assert "<script>" in preview, preview
    kwargs = captured["kwargs"]
    assert isinstance(kwargs, dict)
    allowed = kwargs.get("allowed_hosts")
    assert allowed is not None and "www.privacy.org.nz" in allowed, allowed


def test_snippets_returns_multiple_hits_for_single_term() -> None:
    text = (
        "First section covers privacy impact assessments for new tools. "
        + ("background context " * 30)
        + "Second section covers privacy transparency and customer notice."
    )
    found = cli.snippets(text, "privacy", limit=2)
    assert len(found) == 2, found
    assert any("impact assessments" in s for s in found), found
    assert any("customer notice" in s for s in found), found
    assert cli.snippets(text, "privacy", limit=0) == []


def test_command_fetch_fails_closed_with_classified_exit_codes() -> None:
    buf = io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=cli.nzfetch.Blocked("waf 403")):
        with redirect_stdout(buf):
            try:
                cli.main(["fetch", "privacy-ai", "--json"])
                raise AssertionError("expected non-zero exit on Blocked")
            except SystemExit as exc:
                assert exc.code == 4, exc.code
    payload = json.loads(buf.getvalue())
    assert payload["ok"] is False and payload["blocked"] is True

    buf = io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=cli.nzfetch.FetchError("502 bad gateway")):
        with redirect_stdout(buf):
            try:
                cli.main(["fetch", "privacy-ai", "--json"])
                raise AssertionError("expected non-zero exit on FetchError")
            except SystemExit as exc:
                assert exc.code == 5, exc.code
    payload = json.loads(buf.getvalue())
    assert payload["ok"] is False and payload["error"] == "network_error"

    buf = io.StringIO()
    with mock.patch.object(
        cli.nzfetch,
        "fetch_bytes",
        return_value=(b"<html><body><nav>Only nav</nav></body></html>", "text/html", "https://www.privacy.org.nz/"),
    ):
        with redirect_stdout(buf):
            try:
                cli.main(["fetch", "privacy-ai", "--json"])
                raise AssertionError("expected non-zero exit on empty content")
            except SystemExit as exc:
                assert exc.code == 6, exc.code
    payload = json.loads(buf.getvalue())
    assert payload["ok"] is False and payload["error"] == "empty_content"


# --- Regression rows for the Hawk round-2 review of PR #385 -----------------

def _run_fetch(body: bytes, argv: list[str], content_type: str = "text/html; charset=utf-8") -> tuple[int, dict]:
    """Run the real CLI entry point with only the nzfetch transport mocked."""

    def fake_fetch_bytes(url: str, **kwargs: object) -> tuple[bytes, str, str]:
        return body, content_type, url

    buf = io.StringIO()
    rc = 0
    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes):
        with redirect_stdout(buf):
            try:
                cli.main(argv)
            except SystemExit as exc:
                rc = int(exc.code or 0)
    return rc, json.loads(buf.getvalue())


def _fetch_html(html_text: str, source: str = "privacy-ai", max_chars: int = 4000) -> tuple[int, dict]:
    return _run_fetch(html_text.encode("utf-8"), ["fetch", source, "--json", "--max-chars", str(max_chars)])


def test_injected_incapsula_beacon_on_normal_page_is_not_blocked() -> None:
    # Failing input (row 8): ~40KB legitimate page, Imperva beacon before </body>.
    filler = "".join(
        f"<p>Agencies should document human oversight for algorithm {i}.</p>" for i in range(600)
    )
    page = (
        "<!doctype html><html><head><title>Algorithm Charter</title></head><body><main>"
        "<h1>AI Artificial intelligence and privacy</h1>" + filler + "</main>"
        '<script type="text/javascript" src="/_Incapsula_Resource?SWJIYLWA=719d34d31c8e3a6e6fffd425f7e032f3&ns=1&cb=1"></script>'
        "</body></html>"
    )
    assert len(page) > 32000
    rc, payload = _fetch_html(page, source="data-algorithm-charter")
    assert rc == 0, (rc, payload)
    assert payload["ok"] is True and not payload.get("blocked"), payload
    assert "AI Artificial intelligence and privacy" in payload["preview"], payload["preview"][:200]


def test_real_challenge_pages_still_blocked() -> None:
    # Own nearby rows: genuine Incapsula and Cloudflare interstitials stay exit 4.
    incapsula = (
        '<html style="height:100%"><head><META NAME="ROBOTS" CONTENT="NOINDEX, NOFOLLOW">'
        '<script src="/_Incapsula_Resource?SWJIYLWA=abc"></script></head><body style="margin:0px;height:100%">'
        '<iframe id="main-iframe" src="/_Incapsula_Resource?CWUDNSAI=9">Request unsuccessful. '
        "Incapsula incident ID: 123-456</iframe></body></html>"
    )
    rc, payload = _fetch_html(incapsula, source="data-algorithm-charter")
    assert rc == 4 and payload["blocked"] is True and payload["error"] == "source_blocked_plain_http", (rc, payload)
    cloudflare = (
        "<!DOCTYPE html><html><head><title>Just a moment...</title>"
        '<script src="/cdn-cgi/challenge-platform/h/b/orchestrate/chl_page/v1"></script></head>'
        "<body><noscript>Enable JavaScript and cookies to continue</noscript></body></html>"
    )
    rc, payload = _fetch_html(cloudflare)
    assert rc == 4 and payload["blocked"] is True, (rc, payload)
    denied = "<html><head><title>Access Denied</title></head><body><h1>Access Denied</h1><p>Reference #18.abc</p></body></html>"
    rc, payload = _fetch_html(denied)
    assert rc == 4 and payload["blocked"] is True, (rc, payload)


def test_short_policy_page_with_cloudflare_script_is_not_blocked() -> None:
    # Review regression: a short, complete policy page with Cloudflare's ordinary
    # JS-detection script must return its content, not exit 4.
    page = (
        "<!doctype html><html><head><title>AI guidance</title></head><body><main>"
        "<h1>Public service AI guidance</h1>"
        "<p>Agencies should assess privacy and human oversight before deploying generative AI tools.</p>"
        "</main>"
        '<script>(function(){var a=document.createElement("script");'
        'a.src="/cdn-cgi/challenge-platform/scripts/jsd/main.js";document.head.appendChild(a);})();</script>'
        "</body></html>"
    )
    rc, payload = _fetch_html(page)
    assert rc == 0, (rc, payload)
    assert payload["ok"] is True and not payload.get("blocked"), payload
    assert "Public service AI guidance" in payload["preview"], payload["preview"]
    # A vendor script with no readable page at all is still a challenge (exit 4).
    perfdrive = (
        "<html><head><script src='/ssq/perfdrive-captcha.js'></script>"
        "</head><body></body></html>"
    )
    rc, payload = _fetch_html(perfdrive)
    assert rc == 4 and payload["blocked"] is True, (rc, payload)


def test_vendor_interstitial_enable_js_prompt_is_blocked() -> None:
    # Recheck-7 regression (#385): a vendor-script interstitial whose only text is a
    # long "enable JavaScript/cookies and reload" prompt is a challenge (exit 4),
    # while short real articles next to the same scripts keep their preview.
    perfdrive = '<script src="/ssq/perfdrive-captcha.js"></script>'
    incap = '<script src="/_Incapsula_Resource?SWJIYLWA=1"></script>'
    prompt = "Please enable JavaScript and cookies, then reload this page to continue."
    article = (
        "<main><h1>Public service AI guidance</h1><p>Agencies should assess privacy and human oversight "
        "before deploying generative AI tools.</p></main>"
    )
    blocked_rows = [
        # exact review repro: 6,100-char leading comment, PerfDrive script, prompt only
        "<html><head><!--" + "x" * 6100 + "-->" + perfdrive + "</head><body><p>" + prompt + "</p></body></html>",
        # own: two-sentence "JavaScript is disabled" prompt without padding
        "<html><head>" + perfdrive + "</head><body><h2>JavaScript is disabled in your browser.</h2>"
        "<p>Please turn on JavaScript and refresh the page to continue.</p></body></html>",
        # own: padded Incapsula interstitial asking only for cookies
        "<html><head><!--" + "y" * 6100 + "-->" + incap + "</head><body><div>Cookies are required. "
        "Enable cookies and reload.</div></body></html>",
        # final9: padded browser-check notice without JavaScript/cookies wording
        "<html><head><!--" + "z" * 6100 + "-->" + perfdrive + "</head><body><p>Please wait while we check your browser. "
        "This will take a few seconds.</p></body></html>",
        # final9: unpunctuated prompt plus a reference ID
        "<html><head><!--" + "z" * 6100 + "-->" + perfdrive + "</head><body><p>Please enable JavaScript and cookies to continue</p>"
        "<p>Reference ID 8f2a-11c0-77aa</p></body></html>",
    ]
    for page in blocked_rows:
        rc, payload = _fetch_html(page)
        assert rc == 4 and payload["blocked"] is True, (rc, payload, page[-200:])
    preview_rows = [
        # final9: real privacy paragraph that mentions turning off cookies
        ("<html><head>" + perfdrive + "</head><body><main><h1>Website privacy</h1><p>We use cookies to understand how visitors "
         "use guidance on generative AI, and you can turn off cookies in your browser at any time.</p></main></body></html>", "Website privacy"),
        # own: prompt plus a short real article behind PerfDrive
        ("<html><head>" + perfdrive + "</head><body><p>" + prompt + "</p>" + article + "</body></html>", "Public service AI guidance"),
        # own: no vendor script, article with an enable-JS notice
        ("<html><body>" + article + "<p>Please enable JavaScript for the best experience.</p></body></html>", "Public service AI guidance"),
        # own: Incapsula beacon on a short article that talks about cookies
        ("<html><body><main><h1>Cookies and AI tools</h1><p>Agencies are required to allow users to refuse cookies.</p>"
         "<p>Generative AI pilots need a privacy impact assessment first.</p></main>" + incap + "</body></html>",
         "privacy impact assessment"),
    ]
    for page, needle in preview_rows:
        rc, payload = _fetch_html(page)
        assert rc == 0 and payload["ok"] is True and not payload.get("blocked"), (rc, payload)
        assert needle in payload["preview"], payload["preview"]


def test_self_closing_svg_does_not_truncate_content() -> None:
    # Failing inputs (rows 9, 10).
    html9 = (
        "<html><body><main><h1>AI and privacy</h1><p>Intro.</p>"
        '<p>Download <svg width="12" height="12" viewBox="0 0 12 12"/> the guidance.</p>'
        "<p>Agencies must complete a PIA before deployment.</p></main></body></html>"
    )
    rc, payload = _fetch_html(html9)
    assert rc == 0 and payload["ok"] is True, (rc, payload)
    assert "Download the guidance." in payload["preview"], payload["preview"]
    assert "Agencies must complete a PIA before deployment." in payload["preview"], payload["preview"]
    html10 = (
        '<html><body><header><svg class="icon" aria-hidden="true" /></header>'
        "<main><p>Agencies must assess privacy risks.</p></main></body></html>"
    )
    rc, payload = _fetch_html(html10)
    assert rc == 0 and payload["ok"] is True, (rc, payload)
    assert payload["preview"] == "Agencies must assess privacy risks.", payload["preview"]


def test_svg_nesting_and_unclosed_svg() -> None:
    # Own nearby rows: nested svg children are stripped; an unclosed svg must not
    # silently swallow the rest of the page; void elements never change depth.
    nested = (
        '<p>Before <svg viewBox="0 0 1 1"><path d="M0 0"/><g><title>ICON_TITLE</title>'
        '<use href="#i"/></g></svg> after.</p><p>Second <img src="a.png"> <br> line.</p>'
    )
    text = cli.strip_html(nested)
    assert "ICON_TITLE" not in text, text
    assert "Before after." in text and "Second" in text and "line." in text, text
    unclosed = "<p>Intro.</p><svg class=\"icon\"><p>Agencies must keep records.</p>"
    assert "Agencies must keep records." in cli.strip_html(unclosed)


def test_review_passing_probe_rows() -> None:
    # Row 2: ~32KB inline script straddling the old 32KB pre-slice, then content.
    blob = "JSLEAK " * 4700
    html2 = (
        "<html><head><script>window.__STATE__ = \"" + blob + "\";</script></head>"
        "<body><h1>AI and privacy</h1><p>Agencies must assess privacy risks.</p></body></html>"
    )
    rc, payload = _fetch_html(html2)
    assert rc == 0 and "JSLEAK" not in payload["preview"], payload["preview"][:200]
    assert "AI and privacy" in payload["preview"] and "Agencies must assess privacy risks." in payload["preview"]

    # Row 3: three spaced hits for one term give more than one snippet.
    filler = " ".join(f"filler{i}" for i in range(80))
    text3 = f"privacy one {filler} privacy two {filler} privacy three"
    assert len(cli.snippets(text3, "privacy", 3)) > 1

    # Row 5: XML prolog, DOCTYPE, macrons and entities preserved.
    html5 = (
        '<?xml version="1.0" encoding="utf-8"?><!DOCTYPE html><html><body>'
        "<p>M&#257;ori data &amp; AI</p><p>Te Tiriti o Waitangi obligations.</p></body></html>"
    )
    rc, payload = _fetch_html(html5)
    assert rc == 0 and payload["preview"].startswith("Māori data & AI\n"), payload
    assert "Te Tiriti" in payload["preview"]

    # Row 6: uppercase NAV with attributes, script with spaced attributes/closer.
    html6 = (
        '<html><body><NAV class="a b"><a>Home</a></NAV>'
        '<script type = "text/javascript">var x="LEAK";</script >'
        "<p>Real policy text.</p></body></html>"
    )
    rc, payload = _fetch_html(html6)
    assert rc == 0 and payload["preview"] == "Real policy text.", payload["preview"]

    # Row 7: PDF source reports metadata only.
    rc, payload = _run_fetch(b"%PDF-1.7\n" + b"x" * 5000, ["fetch", "psc-oia-ai-policy", "--json"], "application/pdf")
    assert rc == 0 and payload["ok"] is True and payload["metadata_only"] is True, payload
    assert payload["bytes_previewed"] == 4096

    # Row 12: script-only HTML fails closed with empty_content (exit 6).
    rc, payload = _fetch_html("<html><head><script>var only = 1;</script></head><body></body></html>")
    assert rc == 6 and payload["error"] == "empty_content", (rc, payload)

    # Row 13: unterminated <script> never leaks JS.
    rc, payload = _fetch_html('<html><body><p>Visible intro.</p><script>var a = "never closed')
    assert rc == 0 and payload["preview"] == "Visible intro.", payload["preview"]

    # Row 14: invalid input exits 2 before any fetch.
    for argv in (["fetch", "privacy-ai", "--max-chars", "0"], ["fetch", "../../etc/passwd"]):
        err = io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=AssertionError("must not fetch")):
            with mock.patch.object(sys, "stderr", err):
                try:
                    cli.main(argv)
                    raise AssertionError(f"expected exit 2 for {argv}")
                except SystemExit as exc:
                    assert exc.code == 2, (argv, exc.code)


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_fetch_strips_large_script_and_nav_and_passes_allowed_hosts()
    test_snippets_returns_multiple_hits_for_single_term()
    test_command_fetch_fails_closed_with_classified_exit_codes()
    test_injected_incapsula_beacon_on_normal_page_is_not_blocked()
    test_real_challenge_pages_still_blocked()
    test_short_policy_page_with_cloudflare_script_is_not_blocked()
    test_vendor_interstitial_enable_js_prompt_is_blocked()
    test_self_closing_svg_does_not_truncate_content()
    test_svg_nesting_and_unclosed_svg()
    test_review_passing_probe_rows()
    print("[PASS] nz-ai-policy parser, snippets, allowed_hosts, and exit-code contract tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
