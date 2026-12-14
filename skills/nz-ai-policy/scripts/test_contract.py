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


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_fetch_strips_large_script_and_nav_and_passes_allowed_hosts()
    test_snippets_returns_multiple_hits_for_single_term()
    test_command_fetch_fails_closed_with_classified_exit_codes()
    print("[PASS] nz-ai-policy parser, snippets, allowed_hosts, and exit-code contract tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
