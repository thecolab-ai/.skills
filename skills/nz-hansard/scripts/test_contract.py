#!/usr/bin/env python3
"""Deterministic repository contract and parser tests for nz-hansard."""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402
import hansard_transcript as ht  # noqa: E402

URL = "https://hansard.parliament.nz/hansard-transcript/2025-10-15"
STAMP = "2026-07-19T00:00:00Z"


def test_nested_span_headings_and_status_scoping() -> None:
    html = """<html><head><title>Hansard - New Zealand Parliament</title></head><body><main>
<h1>Wednesday, 15 October 2025</h1><p>Volume 787</p><p>Sitting date: 15 October 2025</p>
<h2><span>Oral</span> Questions</h2>
<p><span class="HpsSubjectHeading"><span class="num">Question No. 1</span>—Prime Minister</span></p>
<p>Rt Hon CHRIS HIPKINS (Leader of the Opposition): Is the provisional budget forecast awaiting a correction?</p>
<p><span class="HpsProceedingHeading">Government <span>Bills</span></span></p>
<h3><span>Example</span> Amendment Bill</h3>
<p>Rt Hon CHRISTOPHER LUXON (Prime Minister): No provisional measures are planned.</p>
</main></body></html>"""
    rec = ht.parse_transcript(html, URL, STAMP)
    assert rec["transcript_status"] == "official", rec["transcript_status"]
    assert rec["debates"][0]["section"] == "Oral Questions", rec["debates"][0]
    assert rec["debates"][0]["title"] == "Question No. 1—Prime Minister", rec["debates"][0]
    assert rec["debates"][1]["section"] == "Government Bills", rec["debates"][1]
    assert rec["debates"][1]["title"] == "Example Amendment Bill", rec["debates"][1]

    # Neighbouring valid status banners in preamble still detect provisional and corrected.
    prov_html = html.replace("<p>Volume 787</p>", "<p>Volume 787</p><p>Provisional transcript</p>")
    assert ht.parse_transcript(prov_html, URL, STAMP)["transcript_status"] == "provisional"
    corr_html = html.replace("<p>Volume 787</p>", "<p>Volume 787</p><p>Corrected transcript</p>")
    assert ht.parse_transcript(corr_html, URL, STAMP)["transcript_status"] == "corrected"
    draft_html = html.replace("<main>", '<main class="transcript draft">')
    assert ht.parse_transcript(draft_html, URL, STAMP)["transcript_status"] == "provisional"


def test_radware_redirect_and_challenge_classified_as_blocked_exit_4() -> None:
    err_buf = io.StringIO()
    with mock.patch.object(
        cli.nzfetch,
        "fetch_text",
        side_effect=cli.nzfetch.FetchError("outbound URL host is not in the declared allowlist: validate.perfdrive.com"),
    ), mock.patch.object(sys, "argv", ["cli.py", "latest", "--json"]), redirect_stderr(err_buf):
        rc = cli.main()
    assert rc == 4, (rc, err_buf.getvalue())
    payload = json.loads(err_buf.getvalue())
    assert payload["error"] == "blocked", payload

    # HTML challenge page returned with 200 also exits 4 (blocked), not 6.
    err_buf = io.StringIO()
    with mock.patch.object(
        cli.nzfetch,
        "fetch_text",
        return_value="<html><head><title>Radware Page</title></head><body>Radware Captcha</body></html>",
    ), mock.patch.object(sys, "argv", ["cli.py", "latest", "--json"]), redirect_stderr(err_buf):
        rc = cli.main()
    assert rc == 4, (rc, err_buf.getvalue())
    assert json.loads(err_buf.getvalue())["error"] == "blocked"

    # Non-challenge transport error still exits 5 (source_unavailable).
    err_buf = io.StringIO()
    with mock.patch.object(
        cli.nzfetch,
        "fetch_text",
        side_effect=cli.nzfetch.FetchError("HTTP 503 Service Unavailable"),
    ), mock.patch.object(sys, "argv", ["cli.py", "latest", "--json"]), redirect_stderr(err_buf):
        rc = cli.main()
    assert rc == 5, (rc, err_buf.getvalue())
    assert json.loads(err_buf.getvalue())["error"] == "source_unavailable"


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    # Existing fixture regression check
    fixture = (SKILL_DIR / "tests" / "fixtures" / "transcript.html").read_text(encoding="utf-8")
    r = ht.parse_transcript(fixture, URL, STAMP)
    assert r["volume"] == "787" and len(r["turns"]) == 3 and r["transcript_status"] == "official"
    test_nested_span_headings_and_status_scoping()
    test_radware_redirect_and_challenge_classified_as_blocked_exit_4()
    print("[PASS] nz-hansard blocked classification, nested-span headings, and status scoping tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
