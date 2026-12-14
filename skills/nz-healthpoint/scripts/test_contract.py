#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import io
import json
import sys
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL_DIR = Path(__file__).resolve().parents[1]
FIXTURES_DIR = SKILL_DIR / "tests" / "fixtures"
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("nz_healthpoint_contract_cli", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fixture(name: str) -> str:
    return (FIXTURES_DIR / name).read_text(encoding="utf-8")


def test_cmd_search_weekend_flags() -> None:
    cli = _load_cli()
    listing_html = _fixture("search_listing.html")

    # 1. Weekend flags alone (no query, no --type/--region/--near/--open-now) must hit branch endpoint.
    cases = [
        (["search", "--open-saturday", "--json"], ["openWeekends"]),
        (["search", "--open-sunday", "--json"], ["openSundays"]),
        (["search", "--open-weekends", "--json"], ["openWeekends"]),
        (["search", "--open-saturday", "--open-weekends", "--json"], ["openWeekends"]),
    ]
    for argv, expected_options in cases:
        calls: list[tuple[str, dict | None]] = []

        def fake_request(path, params=None, timeout=25):
            calls.append((path, params))
            return listing_html, f"https://www.healthpoint.co.nz{path}"

        buf = io.StringIO()
        with mock.patch.object(cli, "request_text", side_effect=fake_request):
            with contextlib.redirect_stdout(buf):
                cli.main(argv)
        assert calls, f"{argv} made no requests"
        path, params = calls[0]
        assert path == "/pharmacy/", f"{argv} expected /pharmacy/ branch, got {path}"
        assert (params or {}).get("options") == expected_options, (
            f"{argv} expected options={expected_options}, got {params}"
        )
        payload = json.loads(buf.getvalue())
        assert payload["options"] == expected_options, f"{argv} payload options mismatch: {payload}"
        assert payload["count"] == 2

    # 2. Query + weekend flag without other branch flags must NOT fall back to /search and drop options.
    calls = []

    def fake_request_query(path, params=None, timeout=25):
        calls.append((path, params))
        return listing_html, f"https://www.healthpoint.co.nz{path}"

    buf = io.StringIO()
    with mock.patch.object(cli, "request_text", side_effect=fake_request_query):
        with contextlib.redirect_stdout(buf):
            cli.main(["search", "Harbour", "--open-sunday", "--json"])
    assert calls and calls[0][0] == "/pharmacy/", f"query + --open-sunday dropped branch path: {calls}"
    assert (calls[0][1] or {}).get("options") == ["openSundays"], f"dropped options: {calls}"
    payload = json.loads(buf.getvalue())
    assert payload["count"] == 1 and payload["results"][0]["name"] == "Harbour View Pharmacy"

    # 3. Neighbouring combined flags: --type dentist --region Wellington --open-saturday --open-sunday.
    calls = []
    buf = io.StringIO()
    with mock.patch.object(cli, "request_text", side_effect=fake_request_query):
        with contextlib.redirect_stdout(buf):
            cli.main(
                ["search", "dentist", "--type", "dentist", "--region", "Wellington", "--open-saturday", "--open-sunday", "--json"]
            )
    assert calls and calls[0][0] == "/dentistry/", f"combined flags wrong branch: {calls}"
    assert (calls[0][1] or {}).get("region") == "wellington"
    assert (calls[0][1] or {}).get("options") == ["openWeekends", "openSundays"]

    # 4. Neighbouring plain text search (no branch flags) still uses /search.
    calls = []
    search_html = '<html><body><h1>Search results for Harbour <small>&ndash; 0 found</small></h1></body></html>'
    buf = io.StringIO()
    with mock.patch.object(
        cli,
        "request_text",
        side_effect=lambda path, params=None, timeout=25: (calls.append((path, params)) or (search_html, "https://www.healthpoint.co.nz/search")),
    ):
        with contextlib.redirect_stdout(buf):
            cli.main(["search", "Harbour", "--json"])
    assert calls == [("/search", {"q": "Harbour"})], f"plain search regressed: {calls}"

    # 5. Missing query and all branch flags exits with code 2 (invalid input).
    err_buf = io.StringIO()
    with contextlib.redirect_stderr(err_buf):
        try:
            cli.main(["search", "--json"])
        except SystemExit as exc:
            assert exc.code == 2, f"expected exit code 2 for empty search, got {exc.code}"
        else:
            raise AssertionError("empty search must fail")


def test_has_emergency_department_scoping() -> None:
    cli = _load_cli()
    non_ed_html = _fixture("clinic_detail_nested_non_ed.html")
    ed_html = _fixture("hospital_detail_ed.html")

    with mock.patch.object(
        cli,
        "request_text",
        return_value=(non_ed_html, "https://www.healthpoint.co.nz/pharmacy/pharmacy/harbour-view/"),
    ):
        detail = cli.parse_detail("pharmacy/pharmacy/harbour-view")
    assert detail["has_emergency_department"] is False, (
        "non-ED clinic with 'Emergency Department' in nav/footer/related/description must return False"
    )

    with mock.patch.object(
        cli,
        "request_text",
        return_value=(ed_html, "https://www.healthpoint.co.nz/central-city-hospital/"),
    ):
        ed_detail = cli.parse_detail("central-city-hospital")
    assert ed_detail["has_emergency_department"] is True, (
        "legitimate ED hospital page must return has_emergency_department=True"
    )

    # Neighbouring valid ED hospital page where ED appears in a main section heading or services list link.
    heading_ed_html = """<html><body>
      <nav><a href="/public/">Public</a></nav>
      <main><h1>Regional Hospital</h1><h2>Emergency Department</h2><p>Open 24 hours</p></main>
    </body></html>"""
    with mock.patch.object(
        cli,
        "request_text",
        return_value=(heading_ed_html, "https://www.healthpoint.co.nz/regional-hospital/"),
    ):
        assert cli.parse_detail("regional-hospital")["has_emergency_department"] is True

    title_ed_html = """<html><body>
      <main><h1>Wellington Emergency Department</h1></main>
    </body></html>"""
    with mock.patch.object(
        cli,
        "request_text",
        return_value=(title_ed_html, "https://www.healthpoint.co.nz/public/emergency/wellington-ed/"),
    ):
        assert cli.parse_detail("public/emergency/wellington-ed")["has_emergency_department"] is True


def test_nested_and_flat_div_extraction() -> None:
    cli = _load_cli()
    nested_html = _fixture("clinic_detail_nested_non_ed.html")
    flat_html = _fixture("hospital_detail_ed.html")
    listing_html = _fixture("search_listing.html")

    address = cli.extract_address(nested_html)
    assert "12 Lambton Quay" in address and "Level 2" in address and "Wellington Central, Wellington 6011" in address, (
        f"extract_address truncated nested divs: {address!r}"
    )

    description = cli.extract_description(nested_html)
    assert "Community pharmacy and walk-in clinic." in description and "Prescriptions and vaccinations available." in description, (
        f"extract_description truncated nested divs: {description!r}"
    )

    fees = cli.extract_fees(nested_html)
    assert fees == ["Fees apply", "Free for under 14s"], f"extract_fees truncated nested divs: {fees!r}"

    # Neighbouring flat divs must continue to work identically.
    assert cli.extract_address(flat_html) == "2 Park Road, Grafton, Auckland 1023"
    assert cli.extract_description(flat_html) == "Major public hospital providing acute and specialist care."
    assert cli.extract_fees(flat_html) == ["Free for eligible NZ residents", "Charges apply for non-residents"]

    # Search listing with nested address div and 24-hour status.
    parsed = cli.parse_branch_results(listing_html, "https://www.healthpoint.co.nz/pharmacy/")
    assert parsed["source_count"] == 2
    assert len(parsed["results"]) == 2
    first, second = parsed["results"]
    assert "12 Lambton Quay" in first["address"] and "Wellington 6011" in first["address"], (
        f"search-result-locations truncated nested div: {first['address']!r}"
    )
    assert first["open_late_today_after_9pm"] is True
    assert first["computed_open_now"] is True
    assert second["address"] == "45 Cuba Street, Wellington"
    assert second["open_late_today_after_9pm"] is False


def test_time_ranges_24_hours_and_standard() -> None:
    cli = _load_cli()
    late_night = dt.datetime(2026, 7, 19, 23, 30)
    midday = dt.datetime(2026, 7, 19, 12, 0)

    for sample in ("Open 24 hours", "24 hours", "Open 24/7", "24/7", "Open today 24 hours"):
        assert cli.time_ranges_from_text(sample) == [(0, 1440)], f"missed 24h range for {sample!r}"
        assert cli.open_now_from_status(sample, now=late_night) is True, f"open_now failed for {sample!r}"
        assert cli.closes_after(sample, 21) is True, f"closes_after(21) failed for {sample!r}"

    # Fixture detail hours with "Open 24 hours"
    hours = cli.extract_hours(_fixture("clinic_detail_nested_non_ed.html"))
    assert hours["open_late_after_9pm_any_listed_day"] is True
    assert hours["computed_open_now"] is True

    # Neighbouring standard hours and non-24h phrases.
    assert cli.time_ranges_from_text("8:00 AM - 6:00 PM") == [(480, 1080)]
    assert cli.closes_after("8:00 AM - 6:00 PM", 21) is False
    assert cli.open_now_from_status("Open today 8:00 AM - 6:00 PM", now=midday) is True
    assert cli.open_now_from_status("Open today 8:00 AM - 6:00 PM", now=late_night) is False
    assert cli.open_now_from_status("Closed today", now=midday) is False
    assert cli.time_ranges_from_text("24 hours notice required") == []


def test_enrich_open_late_fails_closed() -> None:
    cli = _load_cli()
    candidates = [
        {"id": "pharmacy/pharmacy/p1", "name": "P1", "open_late_today_after_9pm": None},
        {"id": "pharmacy/pharmacy/p2", "name": "P2", "open_late_today_after_9pm": False},
    ]

    # All detail fetches fail with upstream unavailable (5) -> must fail closed with 5.
    err_buf = io.StringIO()
    with mock.patch.object(cli, "parse_detail", side_effect=SystemExit(5)):
        with contextlib.redirect_stderr(err_buf):
            try:
                cli.enrich_open_late([dict(c) for c in candidates])
            except SystemExit as exc:
                assert exc.code == 5, f"expected classified exit code 5, got {exc.code}"
            else:
                raise AssertionError("enrich_open_late swallowed all detail failures and exited 0")

    # All detail fetches fail with blocked (4) -> must fail closed with 4.
    err_buf = io.StringIO()
    with mock.patch.object(cli, "parse_detail", side_effect=SystemExit(4)):
        with contextlib.redirect_stderr(err_buf):
            try:
                cli.enrich_open_late([dict(c) for c in candidates])
            except SystemExit as exc:
                assert exc.code == 4, f"expected classified exit code 4, got {exc.code}"
            else:
                raise AssertionError("enrich_open_late swallowed blocked failures and exited 0")

    # Neighbouring partial failure: 1 fails, 1 succeeds with late hours -> returns the verified item.
    def partial_detail(item_id: str):
        if item_id.endswith("p1"):
            raise SystemExit(5)
        return {"hours": {"open_late_after_9pm_any_listed_day": True}}

    with mock.patch.object(cli, "parse_detail", side_effect=partial_detail):
        out = cli.enrich_open_late([dict(c) for c in candidates])
    assert len(out) == 1 and out[0]["id"] == "pharmacy/pharmacy/p2" and out[0]["open_late_after_9pm"] is True


def test_allowed_hosts_exit_codes_and_finite_json() -> None:
    cli = _load_cli()

    # 1. nzfetch.fetch_bytes must receive allowed_hosts matching SKILL.md.
    with mock.patch.object(
        cli.nzfetch,
        "fetch_bytes",
        return_value=(b"<html></html>", "text/html", "https://www.healthpoint.co.nz/pharmacy/"),
    ) as mocked:
        cli.request_text("/pharmacy/")
    kwargs = mocked.call_args.kwargs
    allowed = set(kwargs.get("allowed_hosts") or ())
    assert allowed == {"www.healthpoint.co.nz"}, f"unexpected allowed_hosts: {kwargs}"

    # 2. Classified exit codes for Blocked (4), RateLimited (4), FetchError (5), JSON schema (6).
    for exc_obj, expected_code in (
        (cli.nzfetch.Blocked("blocked"), 4),
        (cli.nzfetch.RateLimited("429", retry_after="30"), 4),
        (cli.nzfetch.FetchError("HTTP 503"), 5),
    ):
        err_buf = io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc_obj):
            with contextlib.redirect_stderr(err_buf):
                try:
                    cli.request_text("/pharmacy/")
                except SystemExit as exc:
                    assert exc.code == expected_code, f"{type(exc_obj).__name__} exited {exc.code}, expected {expected_code}"
                else:
                    raise AssertionError(f"{type(exc_obj).__name__} must exit {expected_code}")

    err_buf = io.StringIO()
    with mock.patch.object(cli, "request_text", return_value=("<html>not json</html>", "https://www.healthpoint.co.nz/nearme.do")):
        with contextlib.redirect_stderr(err_buf):
            try:
                cli.request_json("/nearme.do", {"q": "Wellington"})
            except SystemExit as exc:
                assert exc.code == 6, f"invalid JSON exited {exc.code}, expected 6"
            else:
                raise AssertionError("invalid JSON must exit 6")

    # 3. Off-domain practice URL rejected with exit code 2.
    err_buf = io.StringIO()
    with contextlib.redirect_stderr(err_buf):
        try:
            cli.detail_path("https://evil.example/pharmacy/foo/")
        except SystemExit as exc:
            assert exc.code == 2, f"off-domain practice URL exited {exc.code}, expected 2"
        else:
            raise AssertionError("off-domain practice URL must be rejected")

    # 4. Non-finite --lat / --lng rejected with exit code 2.
    err_buf = io.StringIO()
    with contextlib.redirect_stderr(err_buf):
        try:
            cli.geocode_near(None, float("nan"), 174.77)
        except SystemExit as exc:
            assert exc.code == 2, f"non-finite lat exited {exc.code}, expected 2"
        else:
            raise AssertionError("non-finite coordinates must be rejected")

    # 5. Non-finite meta coordinates do not emit NaN JSON.
    nan_html = '<html><head><meta itemprop="latitude" content="NaN"><meta itemprop="longitude" content="inf"></head><body><h1>Test Clinic</h1></body></html>'
    with mock.patch.object(cli, "request_text", return_value=(nan_html, "https://www.healthpoint.co.nz/pharmacy/test/")):
        detail = cli.parse_detail("pharmacy/test")
    assert detail["latitude"] is None and detail["longitude"] is None
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cli.emit(detail, True, cli.print_detail)
    assert "NaN" not in buf.getvalue() and "Infinity" not in buf.getvalue()
    json.loads(buf.getvalue())


if __name__ == "__main__":
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        raise SystemExit(rc)
    test_cmd_search_weekend_flags()
    test_has_emergency_department_scoping()
    test_nested_and_flat_div_extraction()
    test_time_ranges_24_hours_and_standard()
    test_enrich_open_late_fails_closed()
    test_allowed_hosts_exit_codes_and_finite_json()
    print("[PASS] contract nz-healthpoint filters, parsers, 24h hours, fail-closed open-late, and allowlist")
    raise SystemExit(0)
