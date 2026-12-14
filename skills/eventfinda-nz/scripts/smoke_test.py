#!/usr/bin/env python3
import contextlib
import importlib.util
import io
import json
import re
import subprocess
import sys
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"
FIXTURES_DIR = SKILL_DIR / "tests" / "fixtures"
NETWORK_SKIP_RE = re.compile(
    r"network error|upstream unavailable|blocked|rate_limited|bot-challenge|awswaf|"
    r"timed? out|http (?:403|406|429|451|5\d\d)|temporary failure|name or service not known",
    re.I,
)


def run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI)] + args,
        capture_output=True,
        text=True,
        cwd=str(SKILL_DIR),
        timeout=60,
    )


def _is_network_skip(result: subprocess.CompletedProcess[str]) -> bool:
    if result.returncode in {4, 5}:
        return True
    return bool(NETWORK_SKIP_RE.search(f"{result.stdout}\n{result.stderr}"))


def _load_cli_module():
    spec = importlib.util.spec_from_file_location("eventfinda_nz_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_skipped_live = 0


def test(name: str, fn, *, live: bool = False):
    global _skipped_live
    prefix = "live " if live else ""
    try:
        outcome = fn()
        if live and outcome == "skip":
            _skipped_live += 1
            print(f"[SKIP] {prefix}{name}")
            return True
        ok = bool(outcome)
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {prefix}{name}")
        return ok
    except subprocess.TimeoutExpired:
        if live:
            _skipped_live += 1
            print(f"[SKIP] {prefix}{name} (timed out)")
            return True
        print(f"[FAIL] {name}")
        print("  error: timed out")
        return False
    except Exception as e:
        print(f"[FAIL] {prefix}{name}")
        print(f"  error: {e}")
        return False


results = []


def test_event_card_fixture():
    module = _load_cli_module()
    source = """
    <div class="card h-event">
      <h2 class="p-summary"><a href="/2026/synthetic-concert/auckland">Synthetic Concert</a></h2>
      <script>_efC(1, 98765)</script>
      <p class="meta-location">Example Theatre, Auckland</p>
      <span class="value-title" title="2026-07-19T19:30:00+12:00">Sun 19 Jul</span>
      <span class="category">Music</span>
      <span class="badge">Free</span>
    </div>
    """
    records = module.event_cards(source, 5)
    assert len(records) == 1
    assert records[0]["id"] == "98765"
    assert records[0]["title"] == "Synthetic Concert"
    assert records[0]["category"] == "Music"
    assert records[0]["url"].startswith("https://www.eventfinda.co.nz/")
    return True


results.append(test("fixture event card parser", test_event_card_fixture))


def test_jsonld_fixtures():
    module = _load_cli_module()

    dict_html = (FIXTURES_DIR / "event-detail-dict-offer-entities.html").read_text(encoding="utf-8")
    url = "https://www.eventfinda.co.nz/2026/rock-and-roll-night/auckland"
    args = module.build_parser().parse_args(["event", url, "--json"])
    out = io.StringIO()
    with mock.patch.object(module, "get", return_value=(dict_html, url, 200)):
        with contextlib.redirect_stdout(out):
            module.cmd_event(args)
    detail = json.loads(out.getvalue())
    ev = detail["event"]
    assert ev["title"] == 'Rock & "Roll" Night'
    assert len(ev["offers"]) == 1
    assert ev["offers"][0]["price"] == "45.00"
    assert ev["offers"][0]["name"] == 'General & "Floor" Admission'

    list_html = (FIXTURES_DIR / "event-detail-list-offers-refs.html").read_text(encoding="utf-8")
    list_url = "https://www.eventfinda.co.nz/2026/winter-jazz-festival/wellington"
    list_args = module.build_parser().parse_args(["event", list_url, "--json"])
    out = io.StringIO()
    with mock.patch.object(module, "get", return_value=(list_html, list_url, 200)):
        with contextlib.redirect_stdout(out):
            module.cmd_event(list_args)
    list_detail = json.loads(out.getvalue())
    assert [o["name"] for o in list_detail["event"]["offers"]] == ["Early Bird GA", "VIP Balcony"]
    assert list_detail["event"]["venue"] == "Wellington Opera House"

    bad_url_res = run(["event", "https://evil.example/2026/show/auckland", "--json"])
    assert bad_url_res.returncode == 7, f"expected exit 7 for off-host URL, got {bad_url_res.returncode}"
    return True


results.append(test("fixture JSON-LD event parser and host guard", test_jsonld_fixtures))


def test_help():
    result = run(["--help"])
    return result.returncode == 0


results.append(test("--help exits 0", test_help))

_first_event_url = None
_upcoming_skipped = False


def test_upcoming():
    global _first_event_url, _upcoming_skipped
    result = run(["upcoming", "--location", "auckland", "--limit", "3", "--json"])
    if result.returncode != 0:
        if _is_network_skip(result):
            _upcoming_skipped = True
            return "skip"
        print(f"  stderr: {result.stderr[:200]}")
        return False
    upcoming = json.loads(result.stdout)
    if not isinstance(upcoming.get("events"), list) or len(upcoming["events"]) < 1:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected upcoming JSON to include events[]")
        return False
    first = upcoming["events"][0]
    if not isinstance(first.get("title"), str) or not isinstance(first.get("url"), str):
        print("  Expected first upcoming event to include title and url")
        return False
    _first_event_url = str(first["url"])
    return True


results.append(test("upcoming auckland returns events[] with title and url", test_upcoming, live=True))


def test_search():
    result = run(["search", "music", "--limit", "3", "--json"])
    if result.returncode != 0:
        if _is_network_skip(result):
            return "skip"
        print(f"  stderr: {result.stderr[:200]}")
        return False
    search = json.loads(result.stdout)
    if not isinstance(search.get("events"), list):
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected search JSON to include events[]")
        return False
    return True


results.append(test("search music returns events[]", test_search, live=True))


def test_event_detail():
    if _upcoming_skipped:
        return "skip"
    if not _first_event_url:
        print("  No event URL captured from upcoming")
        return False
    result = run(["event", _first_event_url, "--json"])
    if result.returncode != 0:
        if _is_network_skip(result):
            return "skip"
        print(f"  stderr: {result.stderr[:200]}")
        return False
    detail = json.loads(result.stdout)
    event = detail.get("event") or {}
    if not event.get("title") or not isinstance(event.get("sessions"), list):
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected event detail JSON to include title and sessions[]")
        return False
    return True


results.append(test("event <url> returns title and sessions[]", test_event_detail, live=True))

if all(results):
    if _skipped_live:
        print(f"[PASS] smoke assertions completed ({_skipped_live} live check(s) skipped due to WAF/network)")
    else:
        print("[PASS] live smoke assertions completed")
    sys.exit(0)
else:
    print(f"{results.count(False)} test(s) failed.")
    sys.exit(1)
