#!/usr/bin/env python3
"""Deterministic repository contract test and regression checks for nz-council."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import stat
import subprocess
import sys
import types
import urllib.parse
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _run_cli(cli, argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with patch.object(sys, "argv", ["cli.py", *argv]), \
            contextlib.redirect_stdout(out), \
            contextlib.redirect_stderr(err):
        try:
            cli.main()
            code = 0
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
    return code, out.getvalue(), err.getvalue()


SAMPLE_EVENTFINDA_LIST_HTML = """
<html><body>
<div class="card h-event">
  <h2 class="p-summary"><a href="/2026/synthetic-concert/auckland">Synthetic Concert</a></h2>
  <script>_efC(1, 98765)</script>
  <p class="meta-location">Example Theatre, Auckland</p>
  <span class="value-title" title="2026-07-19T19:30:00+12:00">Sun 19 Jul</span>
  <span class="category">Music</span>
  <span class="badge">Free</span>
</div>
</body></html>
"""

SAMPLE_EVENTFINDA_DETAIL_HTML = """
<html><head>
<script type="application/ld+json">
[
  {
    "@type": "MusicEvent",
    "name": "Synthetic Concert",
    "url": "https://www.eventfinda.co.nz/2026/synthetic-concert/auckland",
    "startDate": "2026-07-19T19:30:00+12:00",
    "endDate": "2026-07-19T21:30:00+12:00",
    "location": {"@type": "Place", "name": "Example Theatre", "address": {"streetAddress": "1 Queen St", "addressLocality": "Auckland", "addressCountry": "NZ"}}
  }
]
</script>
</head><body></body></html>
"""

SAMPLE_AKL_LISTING_HTML = """
<div class="card card-shadow">
  <a class="card-inner-wrap" href="/locations/tepid-baths/">
    <h3 class="card-title">Tepid Baths</h3>
    <p>100 Customs Street West, Auckland</p>
  </a>
</div>
"""


def regression_checks() -> None:
    cli = _load_module("nz_council_contract_cli", SCRIPTS / "cli.py")

    # 1. Entry scripts preserve executable permissions (0755)
    for script_name in ("cli.py", "smoke_test.py", "test_contract.py"):
        mode = stat.S_IMODE(os.stat(SCRIPTS / script_name).st_mode)
        assert (mode & 0o111) == 0o111, f"{script_name} is not executable (mode={oct(mode)})"

    # 2. portal.aucklandleisure.co.nz in SKILL.md allowed_domains and cli.ALLOWED_HOSTS
    skill_text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    m = re.search(r'thecolab\.allowed_domains:\s*"([^"]+)"', skill_text)
    assert m is not None, "thecolab.allowed_domains missing from SKILL.md"
    declared_domains = set(m.group(1).split(","))
    assert "portal.aucklandleisure.co.nz" in declared_domains, (
        "portal.aucklandleisure.co.nz missing from SKILL.md thecolab.allowed_domains"
    )
    assert hasattr(cli, "ALLOWED_HOSTS"), "cli.ALLOWED_HOSTS missing"
    assert "portal.aucklandleisure.co.nz" in cli.ALLOWED_HOSTS, (
        "portal.aucklandleisure.co.nz missing from cli.ALLOWED_HOSTS"
    )

    # Disallowed outbound host must fail closed without hitting network
    body, _url, _status, error = cli.fetch_text_result("https://evil.example.invalid/secret")
    assert body is None and error and "allowlist" in error.lower(), (
        f"disallowed host was not rejected: body={body!r} error={error!r}"
    )

    # 3. smoke_test.py test_events handles WAF/blocked/timeout skips safely
    smoke_src = (SCRIPTS / "smoke_test.py").read_text(encoding="utf-8")
    assert 'if __name__ == "__main__":' in smoke_src, (
        "smoke_test.py must guard execution under __main__ for deterministic import testing"
    )
    smoke = _load_module("nz_council_contract_smoke", SCRIPTS / "smoke_test.py")

    for label, rc, stderr, stdout in (
        ("HTTP 403", 4, "nz-council: network error (blocked) calling https://www.eventfinda.co.nz: HTTP 403", ""),
        ("HTTP 429", 4, "nz-council: network error: rate_limited calling https://www.eventfinda.co.nz: HTTP 429", ""),
        ("timeout", 5, "nz-council: timed out calling https://www.eventfinda.co.nz", ""),
    ):
        buf = io.StringIO()
        fake = subprocess.CompletedProcess([], rc, stdout, stderr)
        with patch.object(smoke, "run", return_value=fake), contextlib.redirect_stdout(buf):
            ok = smoke.test_events()
        assert ok is True, f"test_events should skip on {label}, got False"
        assert "[SKIP]" in buf.getvalue(), f"test_events did not print [SKIP] on {label}: {buf.getvalue()!r}"

    # Must NOT skip on browser_launch_failed or schema failure
    for label, rc, stderr, stdout in (
        ("browser_launch_failed", 1, "", json.dumps({"error": "browser_launch_failed", "message": "failed"})),
        ("schema_error", 6, "nz-council: invalid JSON from https://www.eventfinda.co.nz", ""),
    ):
        buf = io.StringIO()
        fake = subprocess.CompletedProcess([], rc, stdout, stderr)
        with patch.object(smoke, "run", return_value=fake), contextlib.redirect_stdout(buf):
            ok = smoke.test_events()
        assert ok is False, f"test_events must NOT skip on {label}"
        assert "[SKIP]" not in buf.getvalue(), f"test_events printed [SKIP] on {label}"

    # Neighbouring valid events smoke response passes without SKIP
    buf = io.StringIO()
    fake_ok = subprocess.CompletedProcess([], 0, json.dumps({"events": [{"title": "Market"}]}), "")
    with patch.object(smoke, "run", return_value=fake_ok), contextlib.redirect_stdout(buf):
        assert smoke.test_events() is True
    assert "[SKIP]" not in buf.getvalue()

    # 4. --browser wired on events, event, and live councils; rejected on static-only councils
    fake_cloak = types.SimpleNamespace(launch=lambda **kw: None)

    # 4a. events --browser falls back to CloakBrowser when direct HTTP is blocked
    browser_calls: list[str] = []
    def fake_browser_events(url: str, timeout_ms: int = 90000) -> str:
        browser_calls.append(url)
        return SAMPLE_EVENTFINDA_LIST_HTML

    with patch.dict(sys.modules, {"cloakbrowser": fake_cloak}), \
            patch.object(cli, "fetch_text_result", return_value=(None, "https://www.eventfinda.co.nz/whatson/events/new-zealand", None, "network error (blocked): HTTP 403")), \
            patch.object(cli, "fetch_text_cloakbrowser", side_effect=fake_browser_events):
        code, stdout, stderr = _run_cli(cli, ["events", "--limit", "3", "--json", "--browser"])
    assert code == 0, f"events --browser failed: code={code} stderr={stderr!r}"
    assert len(browser_calls) == 1, f"events --browser did not call fetch_text_cloakbrowser: {browser_calls}"
    ev_payload = json.loads(stdout)
    assert len(ev_payload["events"]) == 1 and ev_payload["events"][0]["title"] == "Synthetic Concert"

    # 4b. event --browser falls back to CloakBrowser when direct HTTP is blocked
    browser_calls.clear()
    def fake_browser_event(url: str, timeout_ms: int = 90000) -> str:
        browser_calls.append(url)
        return SAMPLE_EVENTFINDA_DETAIL_HTML

    with patch.dict(sys.modules, {"cloakbrowser": fake_cloak}), \
            patch.object(cli, "fetch_text_result", return_value=(None, "https://www.eventfinda.co.nz/2026/synthetic-concert/auckland", None, "network error (blocked): HTTP 403")), \
            patch.object(cli, "fetch_text_cloakbrowser", side_effect=fake_browser_event):
        code, stdout, stderr = _run_cli(cli, ["event", "/2026/synthetic-concert/auckland", "--json", "--browser"])
    assert code == 0, f"event --browser failed: code={code} stderr={stderr!r}"
    assert len(browser_calls) == 1, "event --browser did not call fetch_text_cloakbrowser"
    detail_payload = json.loads(stdout)
    assert detail_payload["event"]["title"] == "Synthetic Concert"

    # 4c. Live council (akl) --browser falls back to CloakBrowser when direct HTTP is blocked
    browser_calls.clear()
    def fake_browser_akl(url: str, timeout_ms: int = 90000) -> str:
        browser_calls.append(url)
        return SAMPLE_AKL_LISTING_HTML

    with patch.dict(sys.modules, {"cloakbrowser": fake_cloak}), \
            patch.object(cli, "fetch_text_result", return_value=(None, "https://www.aucklandleisure.co.nz/umbraco/surface/LocationListing/RenderLocationListing", None, "network error (blocked): HTTP 403")), \
            patch.object(cli, "fetch_text_cloakbrowser", side_effect=fake_browser_akl), \
            patch.object(cli, "enrich_akl_hours", side_effect=lambda cards: cards):
        code, stdout, stderr = _run_cli(cli, ["pools", "--council", "akl", "--limit", "1", "--json", "--browser"])
    assert code == 0, f"pools --council akl --browser failed: code={code} stderr={stderr!r}"
    assert len(browser_calls) == 1, "pools --council akl --browser did not call fetch_text_cloakbrowser"
    akl_payload = json.loads(stdout)
    assert len(akl_payload["pools"]) == 1 and akl_payload["pools"][0]["name"] == "Tepid Baths"

    # 4d. Static-only councils explicitly reject --browser with exit 2 (never silent no-op)
    for static_council in ("whg", "rot", "qldc"):
        with patch.dict(sys.modules, {"cloakbrowser": fake_cloak}):
            code, stdout, stderr = _run_cli(cli, ["pools", "--council", static_council, "--json", "--browser"])
        assert code == 2, f"pools --council {static_council} --browser expected exit 2, got {code}"
        err_payload = json.loads(stdout)
        assert err_payload.get("error") == "browser_unsupported", err_payload

    # Neighbouring valid static council call WITHOUT --browser still succeeds
    code, stdout, stderr = _run_cli(cli, ["pools", "--council", "whg", "--json"])
    assert code == 0, f"pools --council whg failed: code={code} stderr={stderr!r}"
    assert len(json.loads(stdout)["pools"]) >= 1

    # 5. pool <name> survives Dunedin (dud) failure when another council matches,
    #    and fails closed with exit 4/5/6 when ALL queried councils fail
    def fake_pool_dud_down(council: str, name: str):
        if council == "dud":
            cli.die("Dunedin page fetch failed for https://www.dunedin.govt.nz/... (network error: HTTP 503)", code=5)
        if council == "akl":
            return (
                {
                    "facility": {
                        "name": "Tepid Baths",
                        "council": "akl",
                        "source_url": "https://www.aucklandleisure.co.nz/locations/tepid-baths/",
                    },
                    "lane_availability_today": None,
                },
                "https://www.aucklandleisure.co.nz",
                [],
            )
        return None, "", []

    with patch.object(cli, "pool_detail_for_council", side_effect=fake_pool_dud_down):
        code, stdout, stderr = _run_cli(cli, ["pool", "Tepid Baths", "--json"])
    assert code == 0, f"pool 'Tepid Baths' died when dud was down: code={code} stderr={stderr!r}"
    assert stderr == "", f"unexpected stderr during recovered pool search: {stderr!r}"
    pool_payload = json.loads(stdout)
    assert pool_payload["facility"]["name"] == "Tepid Baths"
    assert pool_payload.get("warnings"), "expected warning recording Dunedin failure"

    for label, err_msg, err_code, expected_exit in (
        ("all blocked", "network error (blocked) calling source: HTTP 403", 4, 4),
        ("all upstream", "network error calling source: HTTP 503", 5, 5),
        ("all schema", "invalid JSON from source: Expecting value", 6, 6),
    ):
        def _all_fail(council: str, name: str, m=err_msg, c=err_code):
            cli.die(m, code=c)

        with patch.object(cli, "pool_detail_for_council", side_effect=_all_fail):
            code, stdout, stderr = _run_cli(cli, ["pool", "Tepid Baths", "--json"])
        assert code == expected_exit, f"{label}: expected exit {expected_exit}, got {code} (stderr={stderr!r})"

    # Neighbouring valid pool lookup by explicit council
    code, stdout, stderr = _run_cli(cli, ["pool", "ASB Leisure", "--council", "whg", "--json"])
    assert code == 0, f"pool ASB Leisure --council whg failed: code={code} stderr={stderr!r}"
    assert json.loads(stdout)["facility"]["name"] == "Whangarei Aquatic Centre"

    # 6. whg respects --limit on pools and facilities; --limit <= 0 exits 2
    two_whg = [
        dict(cli.WHG_FACILITIES[0]),
        dict(cli.WHG_FACILITIES[0], name="Second Whangarei Pool", id="second-whangarei-pool"),
    ]
    with patch.object(cli, "WHG_FACILITIES", two_whg):
        code, stdout, stderr = _run_cli(cli, ["pools", "--council", "whg", "--limit", "1", "--json"])
        assert code == 0 and len(json.loads(stdout)["pools"]) == 1, f"whg pools ignored --limit 1: {stdout!r}"

        code, stdout, stderr = _run_cli(cli, ["facilities", "--council", "whg", "--type", "pool", "--limit", "1", "--json"])
        assert code == 0 and len(json.loads(stdout)["facilities"]) == 1, f"whg facilities ignored --limit 1: {stdout!r}"

        # Neighbouring valid limit=2 returns both
        code, stdout, stderr = _run_cli(cli, ["pools", "--council", "whg", "--limit", "2", "--json"])
        assert code == 0 and len(json.loads(stdout)["pools"]) == 2

    for bad_argv in (
        ["pools", "--council", "whg", "--limit", "0", "--json"],
        ["pools", "--council", "whg", "--limit", "-5", "--json"],
        ["facilities", "--council", "whg", "--limit", "0", "--json"],
        ["events", "--limit", "0", "--json"],
    ):
        code, stdout, stderr = _run_cli(cli, bad_argv)
        assert code == 2, f"{bad_argv} expected exit 2, got {code} (stdout={stdout!r}, stderr={stderr!r})"

    # 7. Strict JSON output rejects NaN / Infinity (allow_nan=False)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            cli.emit_facility_list(
                {"query": {}, "source_url": "https://www.wdc.govt.nz", "elapsed_ms": float("nan"), "note": None, "pools": []},
                "pools",
                True,
            )
    except ValueError:
        pass
    else:
        raise AssertionError("emit_facility_list allowed NaN in JSON output")

# --- Bot-wall classification through the real fetch_text path (Hawk R2 #467) ---

EF_LISTING_URL = "https://www.eventfinda.co.nz/whatson/events/new-zealand"
EF_EVENT_URL = "https://www.eventfinda.co.nz/2026/x/auckland"

EF_LISTING_VALID = """<!DOCTYPE html>
<html lang="en"><head><title>Events in New Zealand | Eventfinda</title></head>
<body>
<div class="card h-event">
  <h2 class="p-summary"><a href="/2026/te-reo-night/auckland">Te Reo M&#257;ori Night &amp; Kai</a></h2>
  <script>_efC(1, 111)</script>
  <p class="meta-location">Te Puke Marae, Auckland</p>
  <span class="value-title" title="2026-07-01T18:00:00+12:00">Wed 1 Jul</span>
  <span class="category">Community</span>
</div>
<div class="card h-event">
  <h2 class="p-summary"><a href="/2026/night-market/wellington">Night Market</a></h2>
  <script>_efC(1, 222)</script>
  <p class="meta-location">Cuba St, Wellington</p>
  <span class="value-title" title="2026-07-03T17:00:00+12:00">Fri 3 Jul</span>
  <span class="category">Markets</span>
</div>
</body></html>
"""

CF_JSD_INJECT = (
    "<script>(function(){function c(){var b=a.contentDocument||a.contentWindow.document;"
    "if(b){var d=b.createElement('script');d.innerHTML=\"window.__CF$cv$params={r:'8f00',t:'MTcz'};"
    "var a=document.createElement('script');a.nonce='';"
    "a.src='/cdn-cgi/challenge-platform/scripts/jsd/main.js';"
    "document.getElementsByTagName('head')[0].appendChild(a);\";"
    "b.getElementsByTagName('head')[0].appendChild(d)}}})();</script>"
)
IMPERVA_INJECT = '<script type="text/javascript" src="/_Incapsula_Resource?SWJIYLWA=719d34d31c8e3a6e6fffd425f7e032f3"></script>'
PERFDRIVE_INJECT = '<script src="/perfdrive/aperture/aperture.js" async></script>'


def _inject(page: str, snippet: str) -> str:
    return page.replace("</body>", snippet + "\n</body>")


EF_DETAIL_VALID = """<!DOCTYPE html>
<html><head><title>Synthetic Show | Eventfinda</title>
<script type="application/ld+json">
{"@type": "TheaterEvent", "name": "Synthetic Show", "startDate": "2026-08-01T19:30:00+12:00",
 "location": {"@type": "Place", "name": "Example Hall", "address": {"addressLocality": "Auckland", "addressCountry": "NZ"}}}
</script></head><body><h1>Synthetic Show</h1></body></html>
"""

CF_CHALLENGE_PAGE = """<!DOCTYPE html><html lang="en-US"><head><title>Just a moment...</title>
<meta http-equiv="refresh" content="390"></head><body><div class="main-wrapper" role="main">
<noscript>Enable JavaScript and cookies to continue</noscript>
<script>(function(){window._cf_chl_opt={cvId:'3',cZone:'www.eventfinda.co.nz',cType:'managed'};
var a=document.createElement('script');a.src='/cdn-cgi/challenge-platform/h/g/orchestrate/chl_page/v1?ray=8f';
document.getElementsByTagName('head')[0].appendChild(a);}());</script></div></body></html>
"""

IMPERVA_BLOCK_PAGE = (
    '<html style="height:100%"><head><META NAME="ROBOTS" CONTENT="NOINDEX, NOFOLLOW"></head>'
    '<body style="margin:0px;height:100%"><iframe id="main-iframe" src="/_Incapsula_Resource?CWUDNSAI=27&xinfo=1-2-0" '
    'frameborder=0 width="100%" height="100%">Request unsuccessful. Incapsula incident ID: 123-456</iframe></body></html>'
)


class _FakeTransport:
    """URL-routed stand-in for nzfetch.fetch_bytes that still enforces the allowlist."""

    def __init__(self, cli, routes):
        self.cli = cli
        self.routes = routes
        self.calls: list[str] = []

    def __call__(self, url, **kw):
        allowed = kw.get("allowed_hosts")
        if allowed is not None:
            self.cli.nzfetch._validate_outbound_url(url, frozenset(h.lower() for h in allowed))
        self.calls.append(url)
        for prefix, result in self.routes:
            if url.startswith(prefix):
                if isinstance(result, BaseException):
                    raise result
                return result.encode("utf-8"), "text/html; charset=utf-8", url
        raise self.cli.nzfetch.FetchError(f"network error calling {url}: HTTP 503")


def _with_transport(cli, routes, argv):
    transport = _FakeTransport(cli, routes)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=transport), \
            patch.object(cli, "fetch_text_via_cdp", return_value=None), \
            patch.object(cli, "fetch_text_cdp", side_effect=RuntimeError("CDP disabled in tests")):
        code, stdout, stderr = _run_cli(cli, argv)
    assert "Traceback" not in stderr, f"{argv}: traceback\n{stderr}"
    return code, stdout, stderr, transport


def bot_wall_regression_checks() -> None:
    cli = _load_module("nz_council_contract_cli_botwall", SCRIPTS / "cli.py")
    nzf = cli.nzfetch

    # --- Failing input (R2) and nearby variants: injected vendor scripts in a normal page
    for label, snippet in (("cloudflare-jsd", CF_JSD_INJECT), ("imperva", IMPERVA_INJECT), ("perfdrive", PERFDRIVE_INJECT)):
        page = _inject(EF_LISTING_VALID, snippet)
        code, stdout, stderr, _t = _with_transport(cli, [(EF_LISTING_URL, page)], ["events", "--limit", "5", "--json"])
        assert code == 0, f"events with injected {label} script: expected exit 0, got {code} ({stderr!r})"
        titles = [e["title"] for e in json.loads(stdout)["events"]]
        assert titles == ["Te Reo Māori Night & Kai", "Night Market"], f"{label}: {titles}"

    # Event detail (another fetch_text caller) with the Cloudflare JSD injection
    code, stdout, stderr, _t = _with_transport(
        cli, [(EF_EVENT_URL, _inject(EF_DETAIL_VALID, CF_JSD_INJECT))], ["event", EF_EVENT_URL, "--json"]
    )
    assert code == 0, f"event with injected CF script: got {code} ({stderr!r})"
    assert json.loads(stdout)["event"]["title"] == "Synthetic Show"

    # Classifier-level: injected vendor strings alone are not a wall; challenge pages are.
    assert not cli.is_bot_wall(_inject(EF_LISTING_VALID, CF_JSD_INJECT))
    assert not cli.looks_bot_walled(_inject(EF_LISTING_VALID, IMPERVA_INJECT))
    assert cli.is_bot_wall(CF_CHALLENGE_PAGE)
    assert cli.is_bot_wall(IMPERVA_BLOCK_PAGE)
    assert cli.is_bot_wall("<html><head><title>Attention Required! | Cloudflare</title></head><body><h1>Sorry, you have been blocked</h1></body></html>")
    assert cli.is_bot_wall('<html><head></head><body><script src="/perfdrive/validate.js"></script></body></html>')
    assert not cli.is_bot_wall("")

    # --- R1: valid listing (DOCTYPE, &#257; macron, &amp;) unchanged
    code, stdout, stderr, _t = _with_transport(cli, [(EF_LISTING_URL, EF_LISTING_VALID)], ["events", "--limit", "5", "--json"])
    assert code == 0 and len(json.loads(stdout)["events"]) == 2, (code, stderr)
    assert json.loads(stdout)["events"][0]["title"] == "Te Reo Māori Night & Kai"

    # --- R3 / R4: apex URL rewritten to www; path form resolved
    # Apex form built with urlunsplit: it is input that cli rewrites to www, not an outbound host.
    apex_url = urllib.parse.urlunsplit(("https", "eventfinda.co.nz", "/2026/x/auckland", "", ""))
    for arg in (apex_url, "/2026/x/auckland"):
        code, stdout, stderr, t = _with_transport(cli, [(EF_EVENT_URL, EF_DETAIL_VALID)], ["event", arg, "--json"])
        assert code == 0, f"event {arg}: got {code} ({stderr!r})"
        assert t.calls == [EF_EVENT_URL], t.calls
        assert json.loads(stdout)["event"]["title"] == "Synthetic Show"

    # --- H1: hostile event URLs rejected with exit 2 before any fetch
    for arg in (
        "https://evil.example/2026/x/auckland",
        "https://www.eventfinda.co.nz@evil.example/x",
        "http://www.eventfinda.co.nz/2026/x/auckland",
    ):
        code, _o, stderr, t = _with_transport(cli, [], ["event", arg, "--json"])
        assert code == 2 and not t.calls, f"event {arg}: code={code} calls={t.calls}"

    # --- H2: genuine challenge page / Blocked / RateLimited fail closed with exit 4
    for label, result in (
        ("cf challenge page", CF_CHALLENGE_PAGE),
        ("imperva block page", IMPERVA_BLOCK_PAGE),
        ("blocked 403", nzf.Blocked("HTTP 403")),
        ("rate limited 429", nzf.RateLimited("HTTP 429")),
    ):
        code, stdout, stderr, _t = _with_transport(cli, [(EF_LISTING_URL, result)], ["events", "--json"])
        assert code == 4, f"events {label}: expected exit 4, got {code} ({stderr!r})"

    # --- H3: event page with no JSON-LD is schema drift (exit 6)
    code, _o, stderr, _t = _with_transport(
        cli, [(EF_EVENT_URL, "<html><head><title>Show</title></head><body><h1>Show</h1></body></html>")],
        ["event", EF_EVENT_URL, "--json"],
    )
    assert code == 6, f"event without JSON-LD: got {code} ({stderr!r})"

    # --- A4: events --browser falls back to CloakBrowser once when direct fetch is Blocked
    cloak_calls: list[str] = []

    def fake_cloak(url, timeout_ms=90000):
        cloak_calls.append(url)
        return EF_LISTING_VALID

    with patch.dict(sys.modules, {"cloakbrowser": types.SimpleNamespace(launch=lambda **kw: None)}), \
            patch.object(cli, "fetch_text_cloakbrowser", side_effect=fake_cloak):
        code, stdout, stderr, _t = _with_transport(cli, [(EF_LISTING_URL, nzf.Blocked("HTTP 403"))], ["events", "--json", "--browser"])
    cli.BROWSER_MODE = False
    assert code == 0 and len(json.loads(stdout)["events"]) == 2 and len(cloak_calls) == 1, (code, stderr, cloak_calls)

    # --- A5: allowlist admits the Auckland Leisure portal, rejects lookalikes
    assert "portal.aucklandleisure.co.nz" in cli.ALLOWED_HOSTS
    for bad in ("https://evil.example/x", "https://www.eventfinda.co.nz.evil.example/x"):
        body, _u, _s, error = cli.fetch_text_result(bad)
        assert body is None and error and "allowlist" in error.lower(), (bad, error)

    # --- H4: Christchurch POST returning NaN or a non-object fails closed with exit 6
    chc_host = cli.CHC_FILTER_ENDPOINT
    for payload in ('{"results": NaN}', "[1, 2]"):
        code, _o, stderr, _t = _with_transport(cli, [(chc_host, payload)], ["pools", "--council", "chc", "--json"])
        assert code == 6, f"chc payload {payload}: got {code} ({stderr!r})"

    # --- A1: auto pool search survives a Dunedin 503 and records a warning
    code, stdout, stderr, _t = _with_transport(cli, [], ["pool", "Whangarei Aquatic Centre", "--json"])
    assert code == 0, f"auto pool search with Dunedin down: {code} ({stderr!r})"
    payload = json.loads(stdout)
    assert payload["facility"]["name"] == "Whangarei Aquatic Centre"
    assert any("Dunedin" in w for w in payload.get("warnings", [])), payload.get("warnings")

    # --- H6: explicit Auckland search with akl down → 5, blocked → 4
    for result, expected in ((nzf.FetchError("network error calling akl: HTTP 503"), 5), (nzf.Blocked("HTTP 403"), 4)):
        code, _o, stderr, _t = _with_transport(
            cli, [("https://www.aucklandleisure.co.nz", result)], ["pool", "Tepid Baths", "--council", "akl", "--json"]
        )
        assert code == expected, f"akl {result!r}: expected {expected}, got {code} ({stderr!r})"

    # --- H5: auto search with every live council down: non-zero, names unavailable councils
    code, _o, stderr, _t = _with_transport(cli, [], ["pool", "Tepid Baths", "--json"])
    assert code != 0 and "unavailable councils" in stderr and "Dunedin" in stderr, (code, stderr)

    # --- R5: lowercase partial match; unknown name gives suggestions
    code, stdout, stderr, _t = _with_transport(cli, [], ["pool", "whangarei aquatic", "--council", "whg", "--json"])
    assert code == 0 and json.loads(stdout)["facility"]["name"] == "Whangarei Aquatic Centre", (code, stderr)
    code, _o, stderr, _t = _with_transport(cli, [], ["pool", "Nonexistent Baths", "--council", "whg", "--json"])
    assert code == 1 and "Try one of" in stderr, (code, stderr)

    # --- R6 / A3: static councils honour --limit 2 and refuse --browser
    for council in ("rot", "qldc", "has"):
        code, stdout, stderr, _t = _with_transport(cli, [], ["pools", "--council", council, "--limit", "2", "--json"])
        assert code == 0 and len(json.loads(stdout)["pools"]) == 2, f"{council}: {code} {stderr!r}"
    for council in ("whg", "rot", "has"):
        code, stdout, _e, _t = _with_transport(cli, [], ["pools", "--council", council, "--json", "--browser"])
        cli.BROWSER_MODE = False
        assert code == 2 and json.loads(stdout).get("error") == "browser_unsupported", (council, code)

    # --- R7: --limit 500 is accepted for a static council
    code, stdout, stderr, _t = _with_transport(cli, [], ["pools", "--council", "whg", "--limit", "500", "--json"])
    assert code == 0 and json.loads(stdout)["pools"], (code, stderr)


if __name__ == "__main__":
    regression_checks()
    bot_wall_regression_checks()
    raise SystemExit(run_contract_test(SKILL))
