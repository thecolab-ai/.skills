#!/usr/bin/env python3
"""Live smoke tests for fyi-oia-nz (outage-tolerant)."""
import json
import subprocess
import sys
import argparse
import contextlib
import importlib.util
import io
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
CLI = SKILL_DIR / "scripts" / "cli.py"

NETWORK_SKIP_MARKERS = (
    "upstream_unavailable",
    "upstream_blocked",
    "network error",
    "connection",
    "http 5",
    "timed out",
    "timeout",
)


def run(args, timeout: int = 50) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            [sys.executable, str(CLI)] + args,
            text=True,
            capture_output=True,
            cwd=str(SKILL_DIR),
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            args=[sys.executable, str(CLI)] + args,
            returncode=1,
            stdout="",
            stderr=f"command timed out after {timeout}s",
        )


def is_skip(stderr: str, stdout: str = "") -> bool:
    combined = (stdout + " " + stderr).lower()
    return any(marker in combined for marker in NETWORK_SKIP_MARKERS)


def test(name: str, fn) -> bool:
    try:
        ok = fn()
        print(f"[{ 'PASS' if ok else 'FAIL' }] {name}")
        return ok
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] {name}")
        print(f"  error: {exc}")
        return False


def test_help():
    proc = run(["--help"])
    return proc.returncode == 0


def test_authorities():
    proc = run(["authorities", "--tag", "minister", "--limit", "3", "--json"])
    if proc.returncode != 0:
        if is_skip(proc.stderr, proc.stdout):
            print(f"  [SKIP] upstream unavailable: {proc.stderr.strip()[:180]}")
            return True
        print(f"  stderr: {proc.stderr.strip()[:220]}")
        return False
    payload = json.loads(proc.stdout)
    if payload.get("kind") != "authorities":
        print(f"  stdout: {proc.stdout[:220]}")
        return False
    rows = payload.get("authorities")
    return isinstance(rows, list) and len(rows) > 0 and all("minister" in row.get("tags", []) for row in rows)


def test_authorities_query_ministry():
    proc = run(["authorities", "--query", "ministry", "--limit", "2", "--json"])
    if proc.returncode != 0:
        if is_skip(proc.stderr, proc.stdout):
            print(f"  [SKIP] upstream unavailable: {proc.stderr.strip()[:180]}")
            return True
        print(f"  stderr: {proc.stderr.strip()[:220]}")
        return False
    payload = json.loads(proc.stdout)
    return payload.get("kind") == "authorities" and isinstance(payload.get("authorities"), list)


def test_body():
    proc = run(["body", "psc", "--json"])
    if proc.returncode != 0:
        if is_skip(proc.stderr, proc.stdout):
            print(f"  [SKIP] upstream unavailable: {proc.stderr.strip()[:180]}")
            return True
        print(f"  stderr: {proc.stderr.strip()[:220]}")
        return False
    payload = json.loads(proc.stdout)
    if payload.get("kind") != "body":
        print(f"  stdout: {proc.stdout[:220]}")
        return False
    body = payload.get("body", {})
    return bool(body.get("url_name"))


def test_request():
    proc = run(["request", "1039", "--json"])
    if proc.returncode != 0:
        if is_skip(proc.stderr, proc.stdout):
            print(f"  [SKIP] upstream unavailable: {proc.stderr.strip()[:180]}")
            return True
        print(f"  stderr: {proc.stderr.strip()[:220]}")
        return False
    payload = json.loads(proc.stdout)
    if payload.get("kind") != "request":
        print(f"  stdout: {proc.stdout[:220]}")
        return False
    request_data = payload.get("request", {})
    return bool(request_data.get("id"))


def test_events():
    proc = run(["events", "1039", "--json"])
    if proc.returncode != 0:
        if is_skip(proc.stderr, proc.stdout):
            print(f"  [SKIP] upstream unavailable: {proc.stderr.strip()[:180]}")
            return True
        print(f"  stderr: {proc.stderr.strip()[:220]}")
        return False
    payload = json.loads(proc.stdout)
    return payload.get("kind") == "events" and isinstance(payload.get("events"), list)


def import_cli_module():
    spec = importlib.util.spec_from_file_location("fyi_oia_cli", CLI)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_search_parser_fixture():
    cli = import_cli_module()
    rows = cli.parse_search_html(
        '<a href="/request/1234/example_request"><strong>Example &#x27;OIA&#x27; &amp; LGOIMA request</strong></a>'
        "<a href='/request/5678/second'>Second request</a>"
    )
    assert rows == [
        {"id": 1234, "title": "Example 'OIA' & LGOIMA request", "url": "https://fyi.org.nz/request/1234/example_request"},
        {"id": 5678, "title": "Second request", "url": "https://fyi.org.nz/request/5678/second"},
    ], rows
    assert cli.normalize_tag_list("minister defunct") == ["defunct", "minister"]
    assert cli.normalize_tag_list("primary_school school:primary, defunct") == ["defunct", "primary_school", "school:primary"]
    req_id, slug = cli.parse_request_id("request/1039-example-slug")
    assert req_id == "1039" and slug == "/request/1039-example-slug", (req_id, slug)
    # Normal OIA text containing words like "incapacity" or "access denied" must not trip detect_blocked.
    cli.detect_blocked("<html><body><h1>OIA on incapacity and access denied decisions</h1></body></html>", "https://fyi.org.nz/search/all?query=incapacity")
    return True


def test_search_failure_not_ok():
    cli = import_cli_module()
    def fail_fetch(*_args, **_kwargs):
        raise cli.CliError("upstream_unavailable: forced test failure", status="upstream_unavailable")
    cli.fetch_json = fail_fetch
    cli.fetch_text = fail_fetch
    args = argparse.Namespace(query_terms=["request"], limit=3, json=True)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            cli.cmd_search(args)
    except cli.CliError as exc:
        return exc.status == "upstream_unavailable"
    return False


def test_search():
    proc = run(["search", "budget", "--json", "--limit", "3"])
    if proc.returncode != 0:
        if is_skip(proc.stderr, proc.stdout):
            print(f"  [SKIP] upstream unavailable: {proc.stderr.strip()[:180]}")
            return True
        print(f"  stderr: {proc.stderr.strip()[:220]}")
        return False
    payload = json.loads(proc.stdout)
    if payload.get("kind") != "request_search":
        print(f"  stdout: {proc.stdout[:220]}")
        return False
    rows = payload.get("results")
    return isinstance(rows, list) and len(rows) > 0 and all("&#x27;" not in (r.get("title") or "") for r in rows)


def main() -> None:
    checks = [
        test("fixture FYI search HTML, CSV tags, request IDs and block detection", test_search_parser_fixture),
        test("--help exits 0", test_help),
        test("live authorities --tag minister returns matching authorities[]", test_authorities),
        test("live authorities --query handles CSV text", test_authorities_query_ministry),
        test("fixture search total upstream failure is not OK-empty", test_search_failure_not_ok),
        test("live body psc returns authority metadata", test_body),
        test("live request 1039 returns request metadata", test_request),
        test("live events 1039 returns events list", test_events),
        test("live search budget returns request_search results", test_search),
    ]
    if all(checks):
        print("All smoke tests passed")
        sys.exit(0)
    failed = checks.count(False)
    print(f"{failed} test(s) failed")
    sys.exit(1)


if __name__ == "__main__":
    main()
