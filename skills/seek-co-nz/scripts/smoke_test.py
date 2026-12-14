#!/usr/bin/env python3
"""Fixture and live smoke tests for the SEEK.co.nz skill."""
from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
from contextlib import redirect_stderr
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CLI = ROOT / "skills" / "seek-co-nz" / "scripts" / "cli.py"


def load_cli():
    spec = importlib.util.spec_from_file_location("seek_cli", CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _is_network_skip(proc: subprocess.CompletedProcess[str]) -> bool:
    if proc.returncode in {4, 5}:
        return True
    detail = f"{proc.stderr}\n{proc.stdout}".lower()
    return any(
        m in detail
        for m in ("network error", "blocked after", "upstream unavailable", "timed out", "http 403", "http 429", "http 5")
    )


def run_json(*args: str) -> dict | None:
    try:
        proc = subprocess.run(
            [sys.executable, str(CLI), *args, "--json"],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        print(f"[SKIP] live SEEK {' '.join(args[:2])}: timed out")
        return None
    if proc.returncode != 0:
        if _is_network_skip(proc):
            print(f"[SKIP] live SEEK {' '.join(args[:2])}: upstream unavailable/blocked")
            return None
        raise AssertionError(f"command failed ({proc.returncode}): {proc.args}\nSTDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}")
    return json.loads(proc.stdout)


def main() -> int:
    cli = load_cli()

    # 1. Basic & nested-tag job card parsing (including nested <span> inside <span>)
    fixture = (
        '<h1>1 jobs</h1>'
        '<article data-testid="job-card" data-job-id="123">'
        '<a data-automation="jobTitle" href="/job/123"><span>Senior</span> Python Developer</a>'
        '<span data-automation="jobCompany"><span>Fixture</span> Ltd</span>'
        '<span data-automation="jobLocation">Auckland</span>'
        '</article>'
    )
    parsed = cli.parse_search_page(fixture, source_url="https://nz.seek.com/python-jobs", elapsed_ms=1, limit=3)
    assert parsed["returned_count"] == 1 and parsed["jobs"][0]["job_id"] == "123", parsed
    assert parsed["jobs"][0]["company"] == "Fixture Ltd", f"nested same-tag truncated: {parsed['jobs'][0]['company']!r}"
    assert parsed["jobs"][0]["title"] == "Senior Python Developer"
    print("[PASS] fixture SEEK job card and nested same-tag text parsing")

    # 2. Valid empty search page (0 jobs) succeeds cleanly
    empty_ok = cli.parse_search_page("<h1>0 jobs</h1>", source_url="https://nz.seek.com/zzz-jobs", elapsed_ms=1, limit=3)
    assert empty_ok["returned_count"] == 0 and empty_ok["total_count"] == 0

    # 3. Markup drift / soft-404 fails closed (exit 6) on search and detail
    for label, fn in (
        ("search drift", lambda: cli.parse_search_page("<html><body><h1>Something went wrong</h1></body></html>", source_url="https://nz.seek.com/x-jobs", elapsed_ms=1, limit=3)),
        ("detail soft-404", lambda: cli.parse_detail_page("<html><body><h1>Page not found</h1></body></html>", source_url="https://nz.seek.com/job/999", elapsed_ms=1)),
    ):
        try:
            with redirect_stderr(io.StringIO()):
                fn()
            raise AssertionError(f"{label} silently exited 0")
        except SystemExit as exc:
            assert exc.code == 6, f"expected exit 6 for {label}, got {exc.code}"
    print("[PASS] fixture SEEK search and detail fail closed on markup drift / soft-404")

    # 4. Minified window.SK_DL assignment without trailing newline parses cleanly
    minified_detail = (
        '<script>window.SK_DL={"jobId":"96105415","jobTitle":"Python Engineer","advertiserName":"Kiwibank"};window.OTHER=1;</script>'
        '<div data-automation="jobAdDetails"><div><p>Build systems.</p></div></div>'
    )
    det = cli.parse_detail_page(minified_detail, source_url="https://nz.seek.com/job/96105415", elapsed_ms=1)
    assert det["job"]["job_id"] == "96105415", f"minified SK_DL failed: {det['job']}"
    assert det["job"]["company"] == "Kiwibank"
    assert det["job"]["description"] == "Build systems."
    print("[PASS] fixture SEEK minified SK_DL assignment and nested jobAdDetails parsing")

    # 5. Symbol-only search queries and non-numeric job IDs fail with exit 2 before fetching
    for bad_args in (
        ["search", "+++", "--json"],
        ["search", "python", "--where", "!!!", "--json"],
        ["job", "not-a-job-id", "--json"],
        ["job", "abc123def", "--json"],
    ):
        proc = subprocess.run(
            [sys.executable, str(CLI), *bad_args],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=30,
        )
        assert proc.returncode == 2, f"expected exit 2 for {bad_args}, got {proc.returncode}: {proc.stderr}"
    print("[PASS] fixture SEEK symbol-only queries and non-numeric job IDs rejected with exit 2")

    # 6. allowed_hosts enforced
    assert hasattr(cli, "ALLOWED_HOSTS") and "nz.seek.com" in cli.ALLOWED_HOSTS
    try:
        with redirect_stderr(io.StringIO()):
            cli.fetch_text("https://evil.example/job/123")
        raise AssertionError("fetch_text allowed unlisted host")
    except SystemExit as exc:
        assert exc.code != 0
    print("[PASS] fixture SEEK host allowlist enforced")

    search = run_json("search", "python developer", "--where", "Auckland", "--limit", "3")
    if search is None:
        return 0
    jobs = search.get("jobs") or []
    assert search.get("returned_count", 0) >= 1, search
    assert search.get("total_count") is None or search["total_count"] >= search["returned_count"]
    first = jobs[0]
    assert first.get("job_id"), first
    assert first.get("title"), first
    assert first.get("url", "").startswith("https://nz.seek.com/job/"), first

    detail = run_json("job", str(first["job_id"]))
    if detail is None:
        return 0
    job = detail.get("job") or {}
    assert job.get("job_id") == str(first["job_id"]), job
    assert job.get("title"), job
    assert job.get("company"), job
    assert job.get("url", "").startswith("https://nz.seek.com/job/"), job

    print(
        "[PASS] live SEEK search and detail: "
        f"{search['returned_count']} jobs, first={first['job_id']} {first['title']!r}, "
        f"detail_company={job.get('company')!r}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
