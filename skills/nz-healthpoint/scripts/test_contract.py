#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import io
import json
import sys
import urllib.parse
from pathlib import Path
from typing import Any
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

    # 2. Free-text query + weekend flag without --type must not silently narrow to the
    #    pharmacy branch; it fails clearly (exit 2) without any request.
    calls = []

    def fake_request_query(path, params=None, timeout=25):
        calls.append((path, params))
        return listing_html, f"https://www.healthpoint.co.nz{path}"

    with mock.patch.object(cli, "request_text", side_effect=fake_request_query):
        with contextlib.redirect_stderr(io.StringIO()):
            try:
                cli.main(["search", "Harbour", "--open-sunday", "--json"])
            except SystemExit as exc:
                assert exc.code == 2, f"free-text + --open-sunday exited {exc.code}, expected 2"
            else:
                raise AssertionError("free-text query + weekend flag without --type must exit 2")
    assert calls == [], f"free-text + weekend flag must not fetch: {calls}"

    # 2b. With an explicit --type the same query is weekend-filtered within that type.
    calls = []
    buf = io.StringIO()
    with mock.patch.object(cli, "request_text", side_effect=fake_request_query):
        with contextlib.redirect_stdout(buf):
            cli.main(["search", "Harbour", "--type", "pharmacy", "--open-sunday", "--json"])
    assert calls and calls[0][0] == "/pharmacy/", f"typed query + --open-sunday wrong path: {calls}"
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


class _FakeTransport:
    """Routes nzfetch.fetch_bytes by URL so tests exercise request_text and the real parsers."""

    def __init__(self, routes: list[tuple[str, Any]]) -> None:
        self.routes = routes
        self.urls: list[str] = []

    def __call__(self, url, **kwargs):
        self.urls.append(url)
        parsed = urllib.parse.urlparse(url)
        assert parsed.hostname == "www.healthpoint.co.nz", f"off-host fetch attempted: {url}"
        for prefix, response in self.routes:
            if parsed.path.startswith(prefix):
                if isinstance(response, BaseException):
                    raise response
                return response.encode("utf-8"), "text/html", url
        raise AssertionError(f"unexpected fetch: {url}")

    def queries(self) -> list[dict[str, list[str]]]:
        return [urllib.parse.parse_qs(urllib.parse.urlparse(u).query) for u in self.urls]


def _run(cli, argv: list[str], transport: _FakeTransport) -> tuple[int, Any, str]:
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=transport):
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                cli.main(argv)
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
    text = out.getvalue()
    payload = json.loads(text) if code == 0 and "--json" in argv else text
    return code, payload, err.getvalue()


_DENTIST_LISTING = """<html><body><section id="paginator-services">
  <h2>Services <small class="count">1</small></h2>
  <div class="service-card">
    <h4><a href="/dentistry/dentist/smile-dental-wellington/">Smile Dental Wellington</a></h4>
    <div class="search-result-locations">10 Willis Street, Wellington</div>
    <a href="tel:04%20555%200300">04 555 0300</a>
    <p class="opening-hours">Open today 9:00 AM to 1:00 PM</p>
  </div>
</section></body></html>"""

_GP_LISTING = _DENTIST_LISTING.replace("/dentistry/dentist/smile-dental-wellington/", "/gps-accident-urgent-medical-care/gp/city-medical/").replace(
    "Smile Dental Wellington", "City Medical Centre"
)


def test_search_weekend_flags_keep_service_type() -> None:
    """Hawk #471 R8: weekend flags are a filter only and must never switch the service type."""
    cli = _load_cli()

    # (a) Failing input: `search dentist --open-saturday --json` searched pharmacies at the old head.
    t = _FakeTransport([("/dentistry/", _DENTIST_LISTING), ("/pharmacy/", _fixture("search_listing.html"))])
    code, payload, _ = _run(cli, ["search", "dentist", "--open-saturday", "--json"], t)
    assert code == 0, f"search dentist --open-saturday exited {code}"
    assert payload["branch"] == "dentistry", f"weekend flag switched type: {payload['branch']}"
    assert payload["count"] == 1 and payload["results"][0]["name"] == "Smile Dental Wellington", payload
    assert all(urllib.parse.urlparse(u).path == "/dentistry/" for u in t.urls), t.urls
    assert t.queries()[0].get("options") == ["openWeekends"], t.urls

    # Same failure via the other weekend flags and aliases (dental / Dentistry).
    for argv, option in (
        (["search", "dental", "--open-sunday", "--json"], "openSundays"),
        (["search", "Dentistry", "--open-weekends", "--json"], "openWeekends"),
    ):
        t = _FakeTransport([("/dentistry/", _DENTIST_LISTING)])
        code, payload, _ = _run(cli, argv, t)
        assert code == 0 and payload["branch"] == "dentistry" and payload["count"] == 1, (argv, payload)
        assert t.queries()[0].get("options") == [option], (argv, t.urls)

    # (c) Own nearby inputs: gp alias + Saturday + region keeps GP branch and service type;
    #     explicit --type wins over a query; free-text + weekend without --type fails clearly.
    t = _FakeTransport([("/gps-accident-urgent-medical-care/", _GP_LISTING)])
    code, payload, _ = _run(cli, ["search", "gp", "--open-saturday", "--region", "Wellington", "--json"], t)
    assert code == 0 and payload["branch"] == "gps-accident-urgent-medical-care" and payload["service_type"] == "gp", payload
    q = t.queries()[0]
    assert q.get("region") == ["wellington"] and q.get("options") == ["openWeekends"] and q.get("serviceType") == ["gp"], t.urls

    t = _FakeTransport([("/dentistry/", _DENTIST_LISTING)])
    code, payload, _ = _run(cli, ["search", "Smile", "--type", "dentist", "--open-saturday", "--json"], t)
    assert code == 0 and payload["branch"] == "dentistry" and payload["count"] == 1, payload

    t = _FakeTransport([])
    code, _, err = _run(cli, ["search", "smile dental", "--open-saturday", "--json"], t)
    assert code == 2 and "--type" in err and "Traceback" not in err, (code, err)
    assert t.urls == [], f"free-text weekend search must not fetch: {t.urls}"


def test_hawk_471_passing_probe_rows() -> None:
    """Hawk #471 probe rows that already behaved as expected at the reviewed head."""
    cli = _load_cli()
    listing = _fixture("search_listing.html")

    # A1: `search --open-sunday --json` -> /pharmacy/?options=openSundays, 2 results.
    t = _FakeTransport([("/pharmacy/", listing)])
    code, payload, _ = _run(cli, ["search", "--open-sunday", "--json"], t)
    assert code == 0 and payload["count"] == 2 and payload["branch"] == "pharmacy", payload
    assert urllib.parse.urlparse(t.urls[0]).path == "/pharmacy/" and t.queries()[0]["options"] == ["openSundays"]

    # A2: clinic fixture with ED only in nav/script/footer/aside/"Not an ED" -> has_ED false, full nested fields.
    t = _FakeTransport([("/pharmacy/", _fixture("clinic_detail_nested_non_ed.html"))])
    code, payload, _ = _run(cli, ["practice", "pharmacy/pharmacy/harbour-view", "--json"], t)
    assert code == 0 and payload["has_emergency_department"] is False, payload
    assert "Wellington Central, Wellington 6011" in payload["address"]
    assert payload["fees"] == ["Fees apply", "Free for under 14s"]
    assert "Community pharmacy" in payload["description"] and "Prescriptions and vaccinations" in payload["description"]

    # A3: 24-hour phrases -> (0,1440), open now, closes after 9pm.
    late = dt.datetime(2026, 7, 19, 23, 30)
    for sample in ("Open 24 hours", "24 hours", "Monday: 24 Hours, 7 days"):
        assert cli.time_ranges_from_text(sample) == [(0, 1440)], sample
        assert cli.open_now_from_status(sample, now=late) is True and cli.closes_after(sample, 21) is True, sample

    # A4: pharmacies --open-late with every detail page 403 -> exit 4.
    non_late = listing.replace("Open 24 hours", "Open today 9:00 AM to 5:00 PM")
    t = _FakeTransport([("/pharmacy/pharmacy/", cli.nzfetch.Blocked("HTTP 403")), ("/pharmacy/", non_late)])
    code, _, err = _run(cli, ["pharmacies", "--region", "Wellington", "--open-late", "--json"], t)
    assert code == 4 and "open-late candidate" in err, (code, err)

    # A5 / H4: off-host practice URLs rejected with exit 2 and no fetch.
    for bad in ("https://evil.example/public/x/", "https://www.healthpoint.co.nz@evil.example/x"):
        t = _FakeTransport([])
        code, _, err = _run(cli, ["practice", bad, "--json"], t)
        assert code == 2 and t.urls == [] and "allowed_hosts" in err, (bad, code, err)

    # R1: hospital page with an ED practice-name service -> true; other fields unchanged.
    t = _FakeTransport([("/central-city-hospital/", _fixture("hospital_detail_ed.html"))])
    code, payload, _ = _run(cli, ["practice", "central-city-hospital", "--json"], t)
    assert code == 0 and payload["has_emergency_department"] is True
    assert payload["address"] == "2 Park Road, Grafton, Auckland 1023" and payload["phone"] == "09 555 0100"

    # R2: ED only in an <h3> heading inside the description -> true.
    r2 = """<html><body><main><h1>Valley Hospital</h1>
      <div class="section-head"><h3 class="section-header">Description</h3></div>
      <div class="content"><h3>Emergency Department</h3><p>Acute care.</p></div></main></body></html>"""
    t = _FakeTransport([("/public/", r2)])
    code, payload, _ = _run(cli, ["practice", "public/valley-hospital", "--json"], t)
    assert code == 0 and payload["has_emergency_department"] is True, payload

    # R4: macrons/entities, nested address with <br>, two description divs, div fees, 24 hours.
    r4 = """<html><body><main><h1>T&#257;kina M&#257;ori Health &amp; Pharmacy</h1>
      <p class="opening-hours">Open 24 hours</p>
      <ul class="contacts"><li><h4 class="label-text">Street Address</h4>
        <div itemprop="address"><div class="street">1 Te Aro St<br>Unit 3</div><div class="suburb">Te Aro, Whanganui-a-Tara 6011</div></div></li></ul>
      <div class="section-head"><h3 class="section-header">Description</h3></div>
      <div class="content"><div><p>First paragraph.</p></div><div><p>Second paragraph.</p></div></div>
      <section id="section-fees"><h3>Fees and Charges Categorisation</h3>
        <div class="content"><div>Free</div><div>Fees apply</div><div>Low cost</div></div></section>
    </main></body></html>"""
    t = _FakeTransport([("/pharmacy/", r4)])
    code, payload, _ = _run(cli, ["practice", "pharmacy/takina", "--json"], t)
    assert code == 0 and payload["name"] == "Tākina Māori Health & Pharmacy", payload["name"]
    assert "Unit 3" in payload["address"] and "Te Aro, Whanganui-a-Tara 6011" in payload["address"]
    assert "First paragraph." in payload["description"] and "Second paragraph." in payload["description"]
    assert payload["fees"] == ["Free", "Fees apply", "Low cost"]
    assert payload["hours"]["computed_open_now"] is True

    # R5: flat older markup -> same as main.
    r5 = """<html><body><main><h1>Old Clinic</h1>
      <div class="section-head"><h3 class="section-header">Description</h3></div><div class="content">Public hospital.</div>
      <div itemprop="address">5 Main Road, Hamilton</div>
      <h3>Fees and Charges Categorisation</h3></div><div class="content">Free</div></main></body></html>"""
    t = _FakeTransport([("/public/", r5)])
    code, payload, _ = _run(cli, ["practice", "public/old-clinic", "--json"], t)
    assert code == 0 and payload["description"] == "Public hospital." and payload["address"] == "5 Main Road, Hamilton"
    assert payload["fees"] == ["Free"], payload["fees"]

    # R6: search --type pharmacy --region Wellington -> 2 results with full address.
    t = _FakeTransport([("/pharmacy/", listing)])
    code, payload, _ = _run(cli, ["search", "--type", "pharmacy", "--region", "Wellington", "--json"], t)
    assert code == 0 and payload["count"] == 2 and "Wellington 6011" in payload["results"][0]["address"]
    assert t.queries()[0].get("region") == ["wellington"]

    # R7: classic /search?q=dentist with two same-name rows (one with a macron address).
    r7 = """<html><body><h1>Search results for dentist <small>&ndash; 2 found</small></h1><ul>
      <li class="search-result"><h4><a href="/dentistry/dentist/smile-dental-a/">Smile Dental</a></h4>
        <div class="search-result-locations">1 Queen St, Auckland</div><p class="opening-hours">Open 24 hours</p></li>
      <li class="search-result"><h4><a href="/dentistry/dentist/smile-dental-b/">Smile Dental</a></h4>
        <div class="search-result-locations">2 M&#257;ngere Rd, Auckland</div><p class="opening-hours">Closed today</p></li>
    </ul></body></html>"""
    t = _FakeTransport([("/search", r7)])
    code, payload, _ = _run(cli, ["search", "dentist", "--json"], t)
    assert code == 0 and payload["count"] == 2 and urllib.parse.urlparse(t.urls[0]).path == "/search", t.urls
    ids = [r["id"] for r in payload["results"]]
    assert len(set(ids)) == 2 and "Māngere" in payload["results"][1]["address"], payload["results"]
    assert payload["results"][0]["open_late_today_after_9pm"] is True and payload["results"][1]["computed_open_now"] is False

    # H1: NaN/inf meta coordinates -> null in strict JSON.
    h1 = '<html><head><meta itemprop="latitude" content="NaN"><meta itemprop="longitude" content="inf"></head><body><h1>X</h1></body></html>'
    t = _FakeTransport([("/pharmacy/", h1)])
    code, payload, _ = _run(cli, ["practice", "pharmacy/x", "--json"], t)
    assert code == 0 and payload["latitude"] is None and payload["longitude"] is None

    # H2: --lat 95 -> exit 2 with no request.
    t = _FakeTransport([])
    code, _, err = _run(cli, ["search", "--lat", "95", "--lng", "174", "--json"], t)
    assert code == 2 and t.urls == [], (code, err)

    # H3: /nearme.do returning an HTML challenge page -> exit 6.
    t = _FakeTransport([("/nearme.do", "<html><title>Just a moment...</title></html>")])
    code, _, err = _run(cli, ["search", "--type", "pharmacy", "--near", "Wellington", "--json"], t)
    assert code == 6 and "invalid JSON" in err, (code, err)

    # H6: RateLimited 429 -> exit 4 with retry_after.
    t = _FakeTransport([("/pharmacy/", cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))])
    code, _, err = _run(cli, ["search", "--type", "pharmacy", "--json"], t)
    assert code == 4 and "retry_after=30" in err, (code, err)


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
    test_search_weekend_flags_keep_service_type()
    test_hawk_471_passing_probe_rows()
    print("[PASS] contract nz-healthpoint filters, parsers, 24h hours, fail-closed open-late, and allowlist")
    raise SystemExit(0)
