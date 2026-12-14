#!/usr/bin/env python3
"""Deterministic repository contract test and JSON-LD/host fixture checks for this skill."""
import contextlib
import importlib.util
import io
import json
import sys
import urllib.parse
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("eventfinda_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def _run_cmd_event(html_body: str, url: str = "https://www.eventfinda.co.nz/2026/fixture/auckland") -> dict:
    args = cli.build_parser().parse_args(["event", url, "--json"])
    out = io.StringIO()
    with mock.patch.object(cli, "get", return_value=(html_body, url, 200)):
        with contextlib.redirect_stdout(out):
            cli.cmd_event(args)
    return json.loads(out.getvalue())


def _expect_exit(fn, expected_code: int, label: str) -> str:
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            fn()
    except SystemExit as exc:
        assert exc.code == expected_code, f"{label}: expected exit {expected_code}, got {exc.code} (stderr={err.getvalue().strip()!r})"
        return err.getvalue().strip()
    raise AssertionError(f"{label}: expected SystemExit({expected_code}), but succeeded")


def fixture_checks() -> None:
    fixtures_dir = SKILL / "tests" / "fixtures"

    # 1. JSON-LD with &quot;/&amp; entities, spaced type attribute, and dict offers must parse cleanly.
    dict_html = (fixtures_dir / "event-detail-dict-offer-entities.html").read_text(encoding="utf-8")
    objs = cli.json_ld_objects(dict_html)
    assert len(objs) == 2, f"expected 2 JSON-LD objects from entity/spaced-attr fixture, got {len(objs)}"
    detail = _run_cmd_event(dict_html, "https://www.eventfinda.co.nz/2026/rock-and-roll-night/auckland")
    ev = detail["event"]
    assert ev["title"] == 'Rock & "Roll" Night', f"unexpected title: {ev['title']!r}"
    assert ev["description"] == 'Live & "Unplugged" showcase in Auckland.', f"unexpected description: {ev['description']!r}"
    assert ev["venue"] == 'The "Civic" & Town Hall', f"unexpected venue: {ev['venue']!r}"
    assert ev["address"]["street"] == "Queen & Wellesley St"
    assert len(ev["sessions"]) == 2
    assert len(ev["offers"]) == 1, f"dict offers were dropped: {ev['offers']!r}"
    assert ev["offers"][0]["name"] == 'General & "Floor" Admission'
    assert ev["offers"][0]["price"] == "45.00"
    assert ev["offers"][0]["priceCurrency"] == "NZD"
    assert ev["offers"][0]["url"] == "https://www.eventfinda.co.nz/2026/rock-and-roll-night/auckland/tickets?tier=ga&src=web"

    # 2. Neighboring valid input: list offers with both @id ref and inline dict + Place @id ref + deduped sessions.
    list_html = (fixtures_dir / "event-detail-list-offers-refs.html").read_text(encoding="utf-8")
    list_detail = _run_cmd_event(list_html, "https://www.eventfinda.co.nz/2026/winter-jazz-festival/wellington")
    lev = list_detail["event"]
    assert lev["title"] == "Winter Jazz Festival"
    assert lev["venue"] == "Wellington Opera House"
    assert lev["address"]["locality"] == "Wellington"
    assert len(lev["sessions"]) == 2
    assert [o["name"] for o in lev["offers"]] == ["Early Bird GA", "VIP Balcony"]
    assert [o["price"] for o in lev["offers"]] == ["39.50", "79.00"]

    # 3. Non-finite JSON-LD numbers (NaN, Infinity, 1e400) must be rejected and fail closed (exit 6).
    for bad_num in ("NaN", "Infinity", "-Infinity", "1e400"):
        bad_html = (
            '<script type="application/ld+json">'
            f'{{"@type":"MusicEvent","name":"Bad","startDate":"2026-08-01T20:00:00+12:00","offers":{{"@type":"Offer","price":{bad_num}}}}}'
            "</script>"
        )
        assert cli.json_ld_objects(bad_html) == [], f"non-finite JSON-LD {bad_num} should be rejected"
        _expect_exit(lambda h=bad_html: _run_cmd_event(h), 6, f"non-finite JSON-LD {bad_num}")

    # 4. Non-JSON-LD script with data-type="application/ld+json" must not be parsed as JSON-LD.
    decoy_html = '<script data-type="application/ld+json" type="text/javascript">{"@type":"MusicEvent","name":"Decoy"}</script>'
    assert cli.json_ld_objects(decoy_html) == []

    # 5. Missing JSON-LD and HTML error/blocked pages must fail closed with classified exit codes.
    _expect_exit(
        lambda: _run_cmd_event("<html><head><title>404 Not Found</title></head><body>Missing</body></html>"),
        6,
        "404 HTML detail page",
    )
    _expect_exit(
        lambda: _run_cmd_event("<html><head><title>Access Denied</title></head><body>Blocked</body></html>"),
        4,
        "Access Denied HTML detail page",
    )
    upcoming_args = cli.build_parser().parse_args(["upcoming", "--location", "auckland", "--json"])
    with mock.patch.object(cli, "get", return_value=("<html><head><title>503 Service Unavailable</title></head><body>Down</body></html>", "https://www.eventfinda.co.nz/whatson/events/auckland", 200)):
        _expect_exit(lambda: cli.cmd_upcoming(upcoming_args), 6, "503 HTML upcoming page")
    with mock.patch.object(cli, "get", return_value=("", "https://www.eventfinda.co.nz/whatson/events/auckland", 200)):
        _expect_exit(lambda: cli.cmd_upcoming(upcoming_args), 6, "empty HTML upcoming page")

    # 6. allowed_hosts must be enforced on nzfetch.fetch_bytes and off-host/unsafe URLs rejected with exit 7.
    seen_kwargs: list[dict] = []

    def fake_fetch_bytes(url, **kwargs):
        seen_kwargs.append({"url": url, **kwargs})
        return b"<html><body>ok</body></html>", "text/html", url

    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes):
        cli.get("/whatson/events/auckland")
    assert len(seen_kwargs) == 1
    assert set(seen_kwargs[0].get("allowed_hosts") or ()) == {"www.eventfinda.co.nz"}, f"missing/wrong allowed_hosts: {seen_kwargs[0]!r}"

    apex_url = urllib.parse.urlunsplit(("https", ".".join(("eventfinda", "co", "nz")), "/2026/show/auckland", "", ""))
    for bad_url in (
        "https://evil.example/2026/show/auckland",
        "http://www.eventfinda.co.nz/2026/show/auckland",
        "https://www.eventfinda.co.nz:8443/2026/show/auckland",
        "https://user:pass@www.eventfinda.co.nz/2026/show/auckland",
        "//evil.example/2026/show/auckland",
        "ftp://www.eventfinda.co.nz/2026/show/auckland",
        apex_url,
    ):
        _expect_exit(lambda u=bad_url: cli.get(u), 7, f"unsafe URL {bad_url}")

    # 7. nzfetch.Blocked / RateLimited -> exit 4; FetchError -> exit 5; allowlist redirect FetchError -> exit 7.
    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=cli.nzfetch.Blocked("bot-challenge interstitial")):
        _expect_exit(lambda: cli.get("/whatson/events/auckland"), 4, "nzfetch.Blocked")
    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=cli.nzfetch.RateLimited("429", retry_after="60")):
        _expect_exit(lambda: cli.get("/whatson/events/auckland"), 4, "nzfetch.RateLimited")
    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=cli.nzfetch.FetchError("HTTP 502")):
        _expect_exit(lambda: cli.get("/whatson/events/auckland"), 5, "nzfetch.FetchError")
    with mock.patch.object(
        cli.nzfetch,
        "fetch_bytes",
        side_effect=cli.nzfetch.FetchError("outbound URL host is not in the declared allowlist: 'evil.example'"),
    ):
        _expect_exit(lambda: cli.get("/whatson/events/auckland"), 7, "off-host redirect")


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
