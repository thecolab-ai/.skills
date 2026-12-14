#!/usr/bin/env python3
"""Deterministic repository contract and parser tests for nz-hansard."""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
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


HEAD = """<html><head><title>Hansard - New Zealand Parliament</title></head><body><main>
<h1>Wednesday, 15 October 2025</h1><p>Volume 787</p><p>Sitting date: 15 October 2025</p>
"""
TAIL = "</main></body></html>"
# Protocol-relative, as vendors inject it; never fetched by the tests.
VENDOR = "//validate.perfdrive.com"
LISTING = (SKILL_DIR / "tests" / "fixtures" / "listing.html").read_text(encoding="utf-8")


def _run_cli(argv: list[str], fetch) -> tuple[int, str, str]:
    """Run cli.main with nzfetch.fetch_text patched so cli._fetch and the parser run for real."""
    out, err = io.StringIO(), io.StringIO()
    kwargs = {"side_effect": fetch} if callable(fetch) or isinstance(fetch, BaseException) else {"return_value": fetch}
    with mock.patch.object(cli.nzfetch, "fetch_text", **kwargs), mock.patch.object(sys, "argv", ["cli.py", *argv]), redirect_stdout(out), redirect_stderr(err):
        rc = cli.main()
    assert "Traceback" not in err.getvalue(), err.getvalue()
    return rc, out.getvalue(), err.getvalue()


def _transcript(body: str) -> dict:
    rc, out, err = _run_cli(["latest", "--date", "2025-10-15", "--json"], HEAD + body + TAIL)
    assert rc == 0, (rc, err)
    return json.loads(out)["data"]


def test_html5_implied_end_tags() -> None:
    # Review row 11: an unclosed <p> must not swallow the next question heading.
    rec = _transcript("<h2>Oral Questions</h2><h3>Question No. 8</h3><p>Hon F BLACK (Labour): Power?"
                      "<h3>Question No. 9—Defence</h3><p>Hon G GREY (National): Ships?</p>")
    assert [d["title"] for d in rec["debates"]] == ["Question No. 8", "Question No. 9—Defence"], rec["debates"]
    assert [t["text"] for t in rec["turns"]] == ["Power?", "Ships?"], rec["turns"]

    # Review row 12: consecutive unclosed <p> elements are each a turn.
    rec = _transcript("<h3>Question No. 1</h3><p>Hon A ALPHA (Labour): First?<p>Hon B BETA (ACT): Second?</p><p>SPEAKER: Third.</p>")
    assert [t["speaker"] for t in rec["turns"]] == ["Hon A ALPHA", "Hon B BETA", "SPEAKER"], rec["turns"]

    # Review row 13: navigation <li> without </li> before the transcript.
    nav = "<nav><ul><li><a href='/'>Home</a><li><a href='/about'>About</a></ul></nav>"
    rc, out, err = _run_cli(["latest", "--date", "2025-10-15", "--json"], HEAD.replace("<main>", nav + "<main>") + "<h3>Question No. 1</h3><p>SPEAKER: Order.</p>" + TAIL)
    assert rc == 0, (rc, err)
    assert json.loads(out)["data"]["turns"][0]["text"] == "Order.", out

    # Review row 14: a turn paragraph inside a list item is kept as a turn.
    rec = _transcript("<h3>Question No. 2</h3><ul><li><p>Hon C BROWN (ACT): Listed?</p></li></ul>")
    assert rec["turns"][0]["speaker"] == "Hon C BROWN" and rec["turns"][0]["text"] == "Listed?", rec["turns"]

    # Own nearby rows: nested lists, <div> closing <p>, non-void-style <br>, text after a heading span.
    rec = _transcript("<h3>Question No. 3</h3><ul><li>Outer item<ul><li>Inner item</ul> outer tail</li><li>Next item</ul>"
                      "<p>SPEAKER: Before div<div>Divided</div><p>Hon D WHITE (Green): Line one<br>line two</p>"
                      "<p><span class=\"HpsSubjectHeading\">Question No. 4</span></p><p>SPEAKER: After.</p>")
    assert [d["title"] for d in rec["debates"]] == ["Question No. 3", "Question No. 4"], rec["debates"]
    assert [t["text"] for t in rec["turns"]] == ["Before div", "Line one line two", "After."], rec["turns"]
    rows = ht.parse_transcript(HEAD + "<p><span class='HpsSubjectHeading'>Question No. 5</span></p><p>SPEAKER: Yes.</p>" + TAIL, URL, STAMP)
    assert rows["debates"][0]["title"] == "Question No. 5" and rows["turns"][0]["text"] == "Yes."


def test_passing_probe_rows() -> None:
    # Row 6: latest uses the listing; external host link dropped.
    rc, out, err = _run_cli(["latest", "--json"], LISTING)
    assert rc == 0, err
    assert [r["id"] for r in json.loads(out)["data"]] == ["2025-10-15", "2025-10-14"]
    # Row 4 variant: HTTP 200 body "Radware Captcha Page" with no title.
    rc, _, err = _run_cli(["latest", "--date", "2025-10-15", "--json"], "<html><body>Radware Captcha Page</body></html>")
    assert rc == 4 and json.loads(err)["error"] == "blocked", (rc, err)
    # Row 8: uppercase tags, spaced class attribute, entities, macrons, <br/>.
    rec = _transcript('<H2 CLASS = "x">Oral Questions</H2><H3>M&#257;ori Development &amp; Te Reo</H3>'
                      "<P>Hon E RED (Te P&#257;ti M&#257;ori): Kia ora &amp;<br/>t&#275;n&#257; koe.</P>")
    assert rec["debates"][0]["title"] == "Māori Development & Te Reo", rec["debates"]
    assert rec["turns"][0]["text"] == "Kia ora & tēnā koe.", rec["turns"]
    # Row 10: inline emphasis inside a turn.
    rec = _transcript('<h3>Question No. 1</h3><p>SPEAKER: <span class="Emph">Order</span> please.</p>')
    assert rec["turns"][0]["text"] == "Order please.", rec["turns"]
    # Row 15: connection refused is transport failure (5).
    rc, _, err = _run_cli(["latest", "--json"], cli.nzfetch.FetchError("network error: [Errno 111] Connection refused"))
    assert rc == 5 and json.loads(err)["error"] == "source_unavailable", (rc, err)
    # Row 16: rate limited is exit 4.
    rc, _, err = _run_cli(["latest", "--json"], cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert rc == 4 and json.loads(err)["error"] == "rate_limited", (rc, err)
    # Row 17: transcript with no h2/h3 is schema drift (6).
    rc, _, err = _run_cli(["latest", "--date", "2025-10-15", "--json"], HEAD + "<p>SPEAKER: Orphan.</p>" + TAIL)
    assert rc == 6 and json.loads(err)["error"] == "source_schema_failure", (rc, err)
    # Row 18: path-like date is invalid input before any fetch.
    rc, _, err = _run_cli(["oral-questions", "--date", "../../etc", "--json"], AssertionError("must not fetch"))
    assert rc == 2 and json.loads(err)["error"] == "invalid_input", (rc, err)


def test_zero_turns_and_challenge_gating() -> None:
    # Headings but no speaker turns fails closed rather than exiting 0 with nothing.
    rc, _, err = _run_cli(["latest", "--date", "2025-10-15", "--json"], HEAD + "<h3>Question No. 1</h3><p>Debate resumed.</p>" + TAIL)
    assert rc == 6 and "no speaker turns" in json.loads(err)["message"], (rc, err)
    # Vendor scripts injected into a normal page do not make it "blocked".
    fixture = (SKILL_DIR / "tests" / "fixtures" / "transcript.html").read_text(encoding="utf-8")
    for script in ('<script src="' + VENDOR + '/aperture/aperture.js"></script>',
                   '<script src="/_Incapsula_Resource?SWJIYLWA=719d34d31c8e3a6e6fffd425f7e032f3"></script>',
                   '<script src="/cdn-cgi/challenge-platform/scripts/jsd/main.js"></script>'):
        page = fixture.replace("</body>", script + "</body>")
        rc, out, err = _run_cli(["latest", "--date", "2025-10-15", "--json"], page)
        assert rc == 0 and len(json.loads(out)["data"]["turns"]) == 3, (script, rc, err)
        rc, out, err = _run_cli(["latest", "--json"], LISTING.replace("</body>", script + "</body>"))
        assert rc == 0 and len(json.loads(out)["data"]) == 2, (script, rc, err)
    # A large drifted page that merely carries a vendor script is drift (6), not blocked.
    drift = "<html><head><title>Hansard</title></head><body>" + "<p>Redesigned content.</p>" * 200 + '<script src="' + VENDOR + '/x.js"></script></body></html>'
    rc, _, err = _run_cli(["latest", "--date", "2025-10-15", "--json"], drift)
    assert rc == 6, (rc, err)
    # A short challenge interstitial with only a vendor script is blocked (4).
    rc, _, err = _run_cli(["latest", "--date", "2025-10-15", "--json"], '<html><head><title>Please wait</title></head><body><script src="' + VENDOR + '/c.js"></script></body></html>')
    assert rc == 4 and json.loads(err)["error"] == "blocked", (rc, err)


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
    for test in (test_html5_implied_end_tags, test_passing_probe_rows, test_zero_turns_and_challenge_gating):
        test()
        print(f"[PASS] {test.__name__}")
    print("[PASS] nz-hansard blocked classification, nested-span headings, and status scoping tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
