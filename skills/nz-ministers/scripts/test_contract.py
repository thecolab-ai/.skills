#!/usr/bin/env python3
"""Deterministic repository contract and parser fixture tests for nz-ministers."""
from __future__ import annotations

import contextlib
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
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
    # Clearance cookies go to beehive only, never to the DPMC host.
    assert allowed is not None and frozenset(allowed) == {"www.beehive.govt.nz"} < declared, (allowed, declared)

    # Disallowed host must be rejected before any outbound network request.
    try:
        cli._open("https://disallowed.example/rss.xml", {})
    except cli.nzfetch.FetchError as exc:
        assert "allowlist" in str(exc).lower(), str(exc)
    else:
        raise AssertionError("expected _open() to reject off-allowlist host")


LIST_HTML = (FIXTURES / "ministerial_list.html").read_text(encoding="utf-8")
LIST_URL = "https://www.dpmc.govt.nz/our-business-units/cabinet-office/ministers-and-their-portfolios/ministerial-list"


def test_portfolio_lookup_shows_acting_and_the_list_date() -> None:
    rc, out, err = _run(["portfolio", "Minister of Finance", "--json"], {LIST_URL: LIST_HTML})
    assert rc == 0, err
    data = json.loads(out)
    assert data["list_date"] == data["meta"]["latest_data"] == "2026-12-09" and data["meta"]["source_url"] == LIST_URL
    row = data["results"][0]
    assert (row["minister"], row["role"], row["acting"]) == ("Rt Hon Christopher Luxon", "Acting Minister of Finance", True), row
    assert any("Acting arrangements" in note for note in data["notes"]), data["notes"]

    # The human output says both as well.
    rc, out, _ = _run(["portfolio", "finance"], {LIST_URL: LIST_HTML})
    assert rc == 0 and "2026-12-09" in out and "Acting Minister of Finance: Rt Hon Christopher Luxon" in out, out

    # Two people can hold one portfolio: the substantive minister comes first, then the acting one.
    rc, out, _ = _run(["portfolio", "the environment", "--json"], {LIST_URL: LIST_HTML})
    assert [(r["minister"], r["acting"], r["rank"]) for r in json.loads(out)["results"]] == [
        ("Hon Nicola Grigg", False, "outside Cabinet"), ("Hon Penny Simmonds", True, "in Cabinet")], out
    for query, minister in (("prime minister", "Rt Hon Christopher Luxon"), ("rma reform", "Simon Court MP"), ("immigration minister", "Hon Erica Stanford")):
        rc, out, _ = _run(["portfolio", query, "--json"], {LIST_URL: LIST_HTML})
        assert rc == 0 and json.loads(out)["results"][0]["minister"] == minister, (query, out)
    rc, out, err = _run(["portfolio", "Quidditch", "--json"], {LIST_URL: LIST_HTML})
    assert rc == 2 and out == "" and json.loads(err)["error"] == "invalid_input" and "2026-12-09" in err, err


def test_full_list_and_fail_closed() -> None:
    rc, out, err = _run(["list", "--json"], {LIST_URL: LIST_HTML})
    data = json.loads(out)
    assert rc == 0 and data["count"] == 5 and data["results"][4]["party"] == "ACT", err
    stanford = [r["role"] for r in data["results"][1]["roles"]]
    assert len(stanford) == 4 and stanford[3].endswith("Historical Abuse in State Care and in the Care of Faith-based Institutions"), stanford
    for name, page in (
        ("no date", LIST_HTML.replace("as at 9 December 2026", "")),
        ("no Prime Minister", LIST_HTML.replace("Prime Minister</a>", "Chief</a>")),
        ("unknown group", LIST_HTML.replace("Ministers outside Cabinet", "Special Envoys")),
        ("columns moved", LIST_HTML.replace("<h4>", "<h5>").replace("</h4>", "</h5>")),
        ("empty", "<html><h1>Ministerial List as at 9 December 2026</h1></html>"),
    ):
        rc, out, err = _run(["list", "--json"], {LIST_URL: page})
        assert rc == 6 and out == "", (name, rc, err)
    challenge = (FIXTURES / "incapsula_blocked.html").read_text(encoding="utf-8")
    denied = urllib.error.HTTPError(LIST_URL, 403, "Forbidden", {}, io.BytesIO(b""))
    for answer in (challenge, denied):
        rc, out, err = _run(["list", "--json"], {LIST_URL: answer})
        assert rc == 4 and json.loads(err)["blocked"] is True and "was not read" in err, (rc, err)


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


# ---------------------------------------------------------------------------
# Fail-closed drift + Incapsula classification, through the real nzfetch path.
# Only the urllib transport (build_opener) is faked; nzfetch, _open,
# fetch_rss/fetch_protected, the clearance cache and the parsers all run.
# ---------------------------------------------------------------------------

MINISTER_URL = "https://www.beehive.govt.nz/minister/hon-jane-doe"


class _FakeResponse:
    def __init__(self, url: str, body: bytes, content_type: str) -> None:
        self._buf = io.BytesIO(body)
        self._url = url
        self.headers = {"Content-Type": content_type}

    def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)

    def geturl(self) -> str:
        return self._url


class _FakeOpener:
    def __init__(self, routes: dict) -> None:
        self.routes = routes

    def open(self, req, timeout=None):  # noqa: ANN001
        url = req.full_url
        route = self.routes.get(url)
        if route is None:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        if isinstance(route, BaseException):
            raise route
        body, ctype = route if isinstance(route, tuple) else (route, "text/html; charset=utf-8")
        return _FakeResponse(url, body.encode("utf-8") if isinstance(body, str) else body, ctype)


@contextlib.contextmanager
def _transport(routes: dict, *, clearance_ts: float | None = None):
    """Serve `routes` (url -> body | (body, ctype) | exception) through nzfetch's
    real opener path, with no proxy and a private clearance cache file."""
    env = {k: v for k, v in os.environ.items() if k not in ("FETCH_PROXY", "HTTPS_PROXY", "https_proxy")}
    with tempfile.TemporaryDirectory() as tmp:
        cache = os.path.join(tmp, "incap.json")
        if clearance_ts is not None:
            with open(cache, "w", encoding="utf-8") as fh:
                # Written by hand (not json.dump) so a NaN timestamp can be planted.
                fh.write('{"ua": "Mozilla/5.0", "cookie": "incap_ses_1=x", "ts": %s}' % (
                    "NaN" if math.isnan(clearance_ts) else repr(clearance_ts)))
        with (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.object(cli, "CACHE_FILE", cache),
            mock.patch.object(urllib.request, "build_opener", return_value=_FakeOpener(routes)),
            mock.patch.object(urllib.request, "urlopen", side_effect=AssertionError("unexpected direct urlopen")),
        ):
            yield


def _run(argv: list[str], routes: dict, *, clearance_ts: float | None = None) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with _transport(routes, clearance_ts=clearance_ts), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = cli.main(argv)
        except SystemExit as exc:  # argparse
            rc = int(exc.code or 0)
    return rc, out.getvalue(), err.getvalue()


def _profile_html(appointments: str = "", extra_tail: str = "", pad: int = 0) -> str:
    filler = "".join(
        f"<p>Paragraph {i} about the minister's work programme and portfolio priorities.</p>\n"
        for i in range(pad)
    )
    return f"""<!DOCTYPE html>
<html lang="en-NZ"><head><title>Hon Jane Doe | Beehive.govt.nz</title></head>
<body class="taxonomy-term--type-ministers">
<h1 class="minister__title">Hon Jane Doe</h1>
<link rel="canonical" href="{MINISTER_URL}" />
{appointments}
<section class="biography">{filler}</section>
{extra_tail}
</body></html>"""


_APPT_TABLE = """<section class="view-appointments"><table>
<tr><td class="views-field views-field-field-portfolio"><a href="/portfolio/60th-parliament/finance">Finance &amp; Treasury</a></td>
<td class="views-field views-field-field-position">Minister</td>
<td class="views-field views-field-field-archived"><span class="field-content"></span></td></tr>
<tr><td class="views-field views-field-field-portfolio"><a href="https://www.beehive.govt.nz/portfolio/60th-parliament/maori">M&#257;ori Development</a></td>
<td class="views-field views-field-field-position"><span class="field-content">Associate Minister</span></td>
<td class="views-field views-field-field-archived"><span class="field-content"></span></td></tr>
<tr><td class="views-field views-field-field-portfolio"><a href="/portfolio/60th-parliament/transport">Transport</a></td>
<td class="views-field views-field-field-position">Minister</td>
<td class="views-field views-field-field-archived"><span class="field-content">Archived</span></td></tr>
</table></section>"""

_INJECTED_INCAP = '<script type="text/javascript" src="/_Incapsula_Resource?SWJIYLWA=719d34d31c8e3a6e6fffd425f7e032f3&amp;ns=1&amp;cb=1"></script>'


def test_failing_input_rss_html_error_page_exits_6() -> None:
    # Review #443 row 18: 200 HTML "Service unavailable" for rss.xml -> exit 6, not exit 0 count 0.
    rc, out, err = _run(
        ["latest", "--json"],
        {cli.RSS_URL: "<html><body>Service unavailable</body></html>"},
    )
    assert rc == 6, (rc, out, err)
    assert out == "", out
    assert json.loads(err)["error"] == "schema_failure", err


def test_failing_input_rss_without_channel_exits_6() -> None:
    # Review #443 row 19: <rss/> with no <channel> -> exit 6.
    rc, out, err = _run(["latest", "--json"], {cli.RSS_URL: ("<rss/>", "application/rss+xml")})
    assert rc == 6, (rc, out, err)
    assert json.loads(err)["error"] == "schema_failure", err
    # Human (non-JSON) mode fails closed too, with no traceback.
    rc, out, err = _run(["latest"], {cli.RSS_URL: ("<rss version='2.0'/>", "application/xml")})
    assert rc == 6 and "Traceback" not in err and out == "", (rc, out, err)


def test_failing_input_roles_with_no_appointment_rows_exits_6() -> None:
    # Review #443 row 20: cleared profile page, appointments block missing (drift) -> exit 6.
    rc, out, err = _run(
        ["roles", "hon-jane-doe", "--json"],
        {MINISTER_URL: _profile_html(appointments="")},
        clearance_ts=time.time(),
    )
    assert rc == 6, (rc, out, err)
    assert out == "", out
    assert json.loads(err)["error"] == "schema_failure", err
    # Rows present but unparseable (portfolio markers with no matching cells) is drift too.
    broken = '<div class="views-field views-field-field-portfolio">no link here</div>'
    rc, out, err = _run(
        ["roles", "hon-jane-doe", "--json"],
        {MINISTER_URL: _profile_html(appointments=broken)},
        clearance_ts=time.time(),
    )
    assert rc == 6, (rc, out, err)


def test_failing_input_injected_incapsula_script_is_not_a_block() -> None:
    # Review #443 row 21: a cleared, valid profile page (large; the injected script
    # sits after nzfetch's 6000-byte challenge sniff) is content, not a block.
    html = _profile_html(appointments=_APPT_TABLE, extra_tail=_INJECTED_INCAP, pad=120)
    assert len(html) > 8000
    rc, out, err = _run(["roles", "hon-jane-doe", "--json"], {MINISTER_URL: html}, clearance_ts=time.time())
    assert rc == 0, (rc, out, err)
    payload = json.loads(out)
    assert [r["portfolio"] for r in payload["roles"]] == ["Finance & Treasury", "Māori Development"], payload
    rc, out, err = _run(["minister", "hon-jane-doe", "--json"], {MINISTER_URL: html}, clearance_ts=time.time())
    assert rc == 0, (rc, out, err)
    assert json.loads(out)["name"] == "Hon Jane Doe", out
    # Vendor strings alone (challenge-platform / perfdrive / incapsula text) on a real page are not a block.
    assert not cli.is_incapsula(html)
    assert not cli.is_incapsula(_profile_html(extra_tail="<!-- incapsula perfdrive challenge-platform -->", pad=120))


def test_probe_rows_parsers_still_pass() -> None:
    # Row 1
    assert cli._strip_tags("<b>Health &amp; Safety</b> &#39;x&#39;") == "Health & Safety 'x'"
    # Row 6 + 7 + 8: canonical 3 rows (1 archived), entity decode, span-wrapped position,
    # absolute portfolio href, numeric-entity macron.
    roles = cli.parse_minister_roles(_APPT_TABLE, base_url=MINISTER_URL)
    assert [(r["portfolio"], r["position"]) for r in roles] == [
        ("Finance & Treasury", "Minister"),
        ("Māori Development", "Associate Minister"),
    ], roles
    assert roles[1]["url"] == "https://www.beehive.govt.nz/portfolio/60th-parliament/maori", roles
    span_pos = (
        '<div class="views-row"><span class="views-field views-field-field-portfolio"><a href="/portfolio/x">Health</a></span>'
        ' - <span class="views-field views-field-field-position"><span class="field-content">Minister</span></span>'
        ' <span class="views-field views-field-field-archived"><span class="field-content"></span></span></div>'
    )
    assert [r["position"] for r in cli.parse_minister_roles(span_pos)] == ["Minister"]
    # Row 3 + 9: relative and uppercase/query PDF hrefs.
    diary = cli.parse_latest_diary(
        '<aside class="view-ministerial-diaries"><a href="/sites/default/files/x.pdf">PDF</a></aside>'
    )
    assert diary and diary["pdf_url"] == "https://www.beehive.govt.nz/sites/default/files/x.pdf", diary
    diary = cli.parse_latest_diary(
        '<aside class="view-ministerial-diaries"><a href="https://www.beehive.govt.nz/a%20b.PDF?v=2&amp;x=1">PDF</a></aside>'
    )
    assert diary and diary["pdf_url"] == "https://www.beehive.govt.nz/a%20b.PDF?v=2&x=1", diary
    # Row 12: ReDoS guard - 30 broken rows x 2000 spans parse quickly.
    hostile = "".join(
        '<tr><td><span class="views-field views-field-field-portfolio"><a href="/p">P</a></span>'
        + "<span>x</span>" * 2000 + "</td></tr>"
        for _ in range(30)
    )
    start = time.monotonic()
    assert cli.parse_minister_roles(hostile) == []
    assert time.monotonic() - start < 2.0


def test_probe_rows_fetch_paths_still_pass() -> None:
    rss_prolog = (
        '<?xml version="1.0" encoding="utf-8"?>\n<rss version="2.0"><channel><title>Beehive</title>'
        "<item><title>Fish &amp;amp; Game &amp;#039;win&amp;#039;</title>"
        "<link>https://www.beehive.govt.nz/release/fish-game</link><pubDate>Mon, 01 Jun 2026 09:00:00 +1200</pubDate></item>"
        "</channel></rss>"
    )
    # Row 10: RSS with prolog and double-escaped entities.
    rc, out, err = _run(["latest", "--json"], {cli.RSS_URL: (rss_prolog, "application/rss+xml")})
    assert rc == 0, (rc, out, err)
    payload = json.loads(out)
    assert payload["count"] == 1 and payload["results"][0]["title"] == "Fish & Game 'win'", payload
    # Row 11: roles with cleared cache on the valid fixture profile.
    fixture = (FIXTURES / "minister_profile.html").read_text(encoding="utf-8")
    rc, out, err = _run(["roles", "hon-jane-doe", "--json"], {MINISTER_URL: fixture}, clearance_ts=time.time())
    assert rc == 0, (rc, out, err)
    payload = json.loads(out)
    assert payload["name"] == "Hon Jane Doe & Team 'Test'" and payload["count"] == 2, payload
    # Row 13: RSS blocked (HTTP 403) -> exit 4 blocked.
    rc, out, err = _run(
        ["latest", "--json"],
        {cli.RSS_URL: urllib.error.HTTPError(cli.RSS_URL, 403, "Forbidden", {}, None)},
    )
    assert rc == 4 and json.loads(err)["blocked"] is True, (rc, err)
    # Row 14: RSS transport error -> exit 5.
    rc, out, err = _run(["latest", "--json"], {cli.RSS_URL: urllib.error.URLError("connection refused")})
    assert rc == 5 and json.loads(err)["error"] == "upstream_error", (rc, err)
    # Row 15: roles with no clearance -> exit 4 clearance_required.
    rc, out, err = _run(["roles", "hon-jane-doe", "--json"], {MINISTER_URL: fixture})
    assert rc == 4 and json.loads(err)["error"] == "clearance_required", (rc, err)
    # Row 16: clearance cache ts NaN -> treated as no clearance.
    rc, out, err = _run(["roles", "hon-jane-doe", "--json"], {MINISTER_URL: fixture}, clearance_ts=math.nan)
    assert rc == 4 and json.loads(err)["error"] == "clearance_required", (rc, err)
    # Row 17: --limit 0 -> exit 2.
    rc, out, err = _run(["latest", "--limit", "0", "--json"], {})
    assert rc == 2, (rc, err)
    # Real Incapsula challenge served with HTTP 200 to a cleared client -> exit 4 clearance_expired.
    incap = (FIXTURES / "incapsula_blocked.html").read_text(encoding="utf-8")
    with mock.patch.object(cli.nzfetch, "_looks_like_challenge", return_value=False):
        rc, out, err = _run(["roles", "hon-jane-doe", "--json"], {MINISTER_URL: incap}, clearance_ts=time.time())
    assert rc == 4 and json.loads(err)["error"] == "clearance_expired", (rc, err)


def test_nearby_valid_inputs() -> None:
    # RSS with an atom namespace link and channel metadata still parses.
    rss_ns = (
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
        '<atom:link href="https://www.beehive.govt.nz/rss.xml" rel="self"/>'
        "<item><title>Speech to Parliament</title><link>https://www.beehive.govt.nz/speech/to-parliament</link>"
        "<pubDate>Tue, 02 Jun 2026 10:30:00 +1200</pubDate></item></channel></rss>"
    )
    rc, out, err = _run(["latest", "--type", "speech", "--json"], {cli.RSS_URL: (rss_ns, "application/xml")})
    assert rc == 0, (rc, out, err)
    assert json.loads(out)["results"][0]["type"] == "speech", out
    # A minister whose every appointment is archived has rows, so [] is a real answer (exit 0).
    archived_only = """<table><tr>
<td class="views-field views-field-field-portfolio"><a href="/portfolio/old">Old Portfolio</a></td>
<td class="views-field views-field-field-position">Minister</td>
<td class="views-field views-field-field-archived"><span class="field-content">Archived</span></td></tr></table>"""
    rc, out, err = _run(
        ["roles", "hon-jane-doe", "--json"],
        {MINISTER_URL: _profile_html(appointments=archived_only)},
        clearance_ts=time.time(),
    )
    assert rc == 0 and json.loads(out)["roles"] == [], (rc, out, err)
    # `minister` stays tolerant of a missing appointments block (profile still useful).
    rc, out, err = _run(
        ["minister", "hon-jane-doe", "--json"],
        {MINISTER_URL: _profile_html(appointments="", pad=10)},
        clearance_ts=time.time(),
    )
    assert rc == 0 and json.loads(out)["roles"] == [], (rc, out, err)
    # A short non-content interstitial with only an Incapsula script is still a challenge.
    assert cli.is_incapsula('<html><head><script src="/_Incapsula_Resource?SWJIYLWA=1"></script></head><body></body></html>')


def run_parser_tests() -> None:
    for fn in (
        test_strip_tags_unescapes_entities_after_stripping_tags,
        test_parse_minister_roles_bounded_per_row_no_cross_row_leak,
        test_parse_latest_diary_resolves_relative_and_preserves_absolute_pdf_url,
        test_parse_rss_with_prolog_doctype_and_entities_and_schema_failure,
        test_open_passes_declared_allowed_hosts_and_rejects_disallowed_host,
        test_portfolio_lookup_shows_acting_and_the_list_date,
        test_full_list_and_fail_closed,
        test_minister_and_rss_blocks_classify_as_blocked_exit_4,
        test_failing_input_rss_html_error_page_exits_6,
        test_failing_input_rss_without_channel_exits_6,
        test_failing_input_roles_with_no_appointment_rows_exits_6,
        test_failing_input_injected_incapsula_script_is_not_a_block,
        test_probe_rows_parsers_still_pass,
        test_probe_rows_fetch_paths_still_pass,
        test_nearby_valid_inputs,
    ):
        fn()


if __name__ == "__main__":
    run_parser_tests()
    raise SystemExit(run_contract_test(SKILL_DIR))
