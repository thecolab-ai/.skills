#!/usr/bin/env python3
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

S = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(S.parents[1] / "lib"))
sys.path.insert(0, str(S))

import nzfetch
from ero_reports import (
    fetch_reports_index,
    parse_page,
    report_organisation_rows,
    report_sections,
    require_report,
    resolve_report_organisation_url,
    school_id,
)

page = parse_page(
    (S / "tests/fixtures/institution.html").read_text(),
    "https://www.ero.govt.nz/institution/54/auckland-grammar-school",
    "2026-07-19T00:00:00Z",
)
reports = report_sections(page)
assert reports and reports[0]["published_on"] == "2026-05-14" and reports[0]["report_type"] == "Auckland Grammar School"
assert reports[0]["id"].startswith("54/2026-05-14:") and all("999" not in row["source_url"] for row in page["institutions"])
assert {section["heading"] for section in reports[0]["sections"]} >= {"School Evaluation Report", "Findings", "Next steps for improvement", "Expected outcomes"}
actions = [s for s in require_report(reports, reports[0]["id"])["sections"] if "next steps" in s["heading"].casefold()]
assert actions and "equity" in actions[0]["text"]
try:
    require_report(reports, "54/1900-01-01:not-a-report")
except ValueError:
    pass
else:
    raise AssertionError("nonexistent ERO report ID must be rejected")

footer_page = parse_page(
    (S / "tests/fixtures/other_reports_footer.html").read_text(),
    "https://www.ero.govt.nz/institution/54/auckland-grammar-school",
    "2026-09-04T00:00:00Z",
)
footer_reports = report_sections(footer_page)
assert [report["report_type"] for report in footer_reports[:1]] == ["School Evaluation Report"]
assert footer_reports[0]["published_on"] == "2026-05-14"
assert all(report["report_type"] != "Other Reports" for report in footer_reports)

dated_page = parse_page((S / "tests/fixtures/dated_report_body.html").read_text(),
                        "https://www.ero.govt.nz/institution/54/example", "2026-10-08T00:00:00Z")
dated_reports = report_sections(dated_page)
assert len(dated_reports) == 1 and dated_reports[0]['published_on'] == '2026-10-01'
assert dated_reports[0]['school'] == 'Synthetic Secondary School'
assert dated_reports[0]['id'] == '54/2026-10-01:synthetic-secondary-school-october-2026'
assert [part['heading'] for part in dated_reports[0]['sections']] == [
    'Synthetic Secondary School - October 2026',
    'Board Assurance with Regulatory and Legislative Requirements Report 2026 to 2029',
    'Board Administration', 'Further Information', 'About the School']
assert 'Other Reports' not in str(dated_reports)
print('[PASS] fixture current ERO dated report body, void HTML tags and footer boundaries')

# Regression (institution 280): a "Past Reports" listing block holding the
# "Page updated:" footer must not become the latest report or its date.
past_html = (S / "tests/fixtures/past_reports_footer.html").read_text()
past_url = "https://www.ero.govt.nz/institution/280/synthetic-collegiate-school"
past_reports = report_sections(parse_page(past_html, past_url, "2026-10-08T00:00:00Z"))
assert [(r["report_type"], r["published_on"]) for r in past_reports] == [
    ("Synthetic Collegiate School - February 2026", "2026-02-25")]
assert "2026-09-28" not in json.dumps(past_reports)
# Without a listing block the footer falls inside the body; the footer date
# alone must not turn an undated, non-report heading into a dated report.
undated_html = (past_html.replace("<p>25 February 2026</p>", "").replace("<h2>Past Reports</h2>", "")
                .replace("<p>Synthetic Collegiate School 12 April 2021</p>", ""))
assert "Page updated: 12:21AM 28 September 2026" in undated_html
undated_reports = report_sections(parse_page(undated_html, past_url, "2026-10-08T00:00:00Z"))
assert undated_reports == []
# A report-type heading stays a candidate but remains undated.
typed_reports = report_sections(parse_page(
    undated_html.replace("Synthetic Collegiate School - February 2026", "Synthetic Collegiate School Evaluation Report"),
    past_url, "2026-10-08T00:00:00Z"))
assert [(r["report_type"], r["published_on"]) for r in typed_reports] == [
    ("Synthetic Collegiate School Evaluation Report", None)]
latest_probe = subprocess.run(
    [
        sys.executable,
        "-c",
        (
            "import sys; from pathlib import Path; "
            f"S = Path({str(S)!r}); "
            "sys.path.insert(0, str(S / 'scripts')); "
            "import cli as ero_cli; "
            f"ero_cli.resolve_institution_url = lambda *a, **k: {past_url!r}; "
            "ero_cli.nzfetch.fetch_text = lambda *a, **k: (S / 'tests/fixtures/past_reports_footer.html').read_text(); "
            "sys.argv = ['cli.py', 'latest', '280', '--json']; "
            "raise SystemExit(ero_cli.main())"
        ),
    ],
    capture_output=True,
    text=True,
    timeout=45,
    check=False,
)
assert latest_probe.returncode == 0, latest_probe.stderr
latest_env = json.loads(latest_probe.stdout)
assert latest_env["meta"]["latest_data"] == "2026-02-25"
assert latest_env["data"][0]["report_type"] == "Synthetic Collegiate School - February 2026"
print('[PASS] fixture Past Reports listing and Page updated footer are excluded from report candidates and meta.latest_data')

payload = json.loads((S / "tests/fixtures/reports_api.json").read_text())
api_rows = report_organisation_rows(payload, "2026-07-19T00:00:00Z", "54")
assert api_rows == [
    {
        "title": "Auckland Grammar School",
        "source_url": "https://www.ero.govt.nz/institution/54/auckland-grammar-school",
        "retrieved_at": "2026-07-19T00:00:00Z",
    }
]
assert report_organisation_rows(payload, "2026-07-19T00:00:00Z", "Auckland Grammar School") == api_rows
assert resolve_report_organisation_url(payload, "54") == "https://www.ero.govt.nz/institution/54/auckland-grammar-school"
assert report_organisation_rows({"reportOrganisation": []}, "2026-07-19T00:00:00Z", "54") == []
for broken_payload in ({}, {"reportOrganisation": None}, {"reportOrganisation": "oops"}):
    try:
        report_organisation_rows(broken_payload, "2026-07-19T00:00:00Z", "54")
    except ValueError as exc:
        assert "unexpected payload" in str(exc)
    else:
        raise AssertionError("malformed ERO reports payload must fail closed")
    try:
        resolve_report_organisation_url(broken_payload, "54")
    except ValueError as exc:
        assert "unexpected payload" in str(exc)
    else:
        raise AssertionError("malformed ERO reports payload must fail closed")
cli_probe = subprocess.run(
    [
        sys.executable,
        "-c",
        (
            "import sys; from pathlib import Path; "
            f"S = Path({str(S)!r}); "
            "sys.path.insert(0, str(S / 'scripts')); "
            "import cli as ero_cli; "
            "ero_cli.fetch_reports_index = lambda *a, **k: {}; "
            "sys.argv = ['cli.py', 'search', '54', '--json']; "
            "raise SystemExit(ero_cli.main())"
        ),
    ],
    capture_output=True,
    text=True,
    timeout=45,
    check=False,
)
assert cli_probe.returncode == 6
assert "unexpected payload" in cli_probe.stderr
print("[PASS] fixture ERO institution titles, strict report IDs, findings/actions text, section provenance and reports API lookup")

# Regression (Bug 1): fetch_reports_index must use fetch_json (expect_json=True),
# classify HTML WAF interstitials as Blocked (exit 4), and reject non-finite JSON.
seen_fetch_kwargs = []


def _fake_valid_json_bytes(url, **kw):
    seen_fetch_kwargs.append(kw)
    return (S / "tests/fixtures/reports_api.json").read_bytes(), "application/json", url


with patch.object(nzfetch, "fetch_bytes", side_effect=_fake_valid_json_bytes):
    fetched_payload = fetch_reports_index("54")
assert fetched_payload["reportOrganisation"][0]["moeNumberDisplay"] == "54"
assert seen_fetch_kwargs and seen_fetch_kwargs[0].get("expect_json") is True

interstitial_probe = subprocess.run(
    [
        sys.executable,
        "-c",
        (
            "import sys; from pathlib import Path; from unittest.mock import patch; "
            f"S = Path({str(S)!r}); "
            "sys.path.insert(0, str(S / 'scripts')); "
            "import cli as ero_cli, nzfetch; "
            "html = b'<html><body><h1>Service Notice</h1><p>Please enable cookies</p></body></html>'; "
            "sys.argv = ['cli.py', 'search', '54', '--json']\n"
            "with patch.object(nzfetch, 'fetch_bytes', return_value=(html, 'text/html', 'https://www.ero.govt.nz/api/ReportsApi/GetReports')):\n"
            "    raise SystemExit(ero_cli.main())"
        ),
    ],
    capture_output=True,
    text=True,
    timeout=45,
    check=False,
)
assert interstitial_probe.returncode == 4, (interstitial_probe.returncode, interstitial_probe.stderr)
assert json.loads(interstitial_probe.stderr)["error"] == "blocked"

for bad_json in (
    b'{"reportOrganisation": [{"name": "Test", "moeNumber": NaN, "url": "/institution/54/test"}]}',
    b'{"reportOrganisation": [{"name": "Test", "moeNumber": Infinity, "url": "/institution/54/test"}]}',
):
    with patch.object(nzfetch, "fetch_bytes", return_value=(bad_json, "application/json", "https://www.ero.govt.nz/api/ReportsApi/GetReports")):
        try:
            fetch_reports_index("54")
        except ValueError as exc:
            assert "non-finite" in str(exc).lower()
        else:
            raise AssertionError("non-finite JSON must be rejected")

with patch.object(nzfetch, "fetch_bytes", return_value=(b"", "application/json", "https://www.ero.govt.nz/api/ReportsApi/GetReports")):
    try:
        fetch_reports_index("54")
    except nzfetch.FetchError:
        pass
    else:
        raise AssertionError("empty reports API response must fail closed")

nan_cli_probe = subprocess.run(
    [
        sys.executable,
        "-c",
        (
            "import sys; from pathlib import Path; "
            f"S = Path({str(S)!r}); "
            "sys.path.insert(0, str(S / 'scripts')); "
            "import cli as ero_cli; "
            "ero_cli.fetch_reports_index = lambda *a, **k: {'reportOrganisation': [{'name': 'School', 'moeNumber': float('nan'), 'url': '/institution/54/s'}]}; "
            "sys.argv = ['cli.py', 'search', 'School', '--json']; "
            "raise SystemExit(ero_cli.main())"
        ),
    ],
    capture_output=True,
    text=True,
    timeout=45,
    check=False,
)
assert nan_cli_probe.returncode == 6, (nan_cli_probe.returncode, nan_cli_probe.stderr)
print("[PASS] fixture fetch_reports_index uses fetch_json, classifies HTML challenge as exit 4, rejects non-finite/empty JSON")

# Regression (Bug 2 & 3): unclosed/void HTML5 tags inside <nav>/<form> must not lock
# the ignored stack, legitimate copy mentioning captcha/access denied must parse, and
# genuine WAF/block pages must raise nzfetch.Blocked (CLI exit 4).
kw_page = parse_page(
    (S / "tests/fixtures/nav_form_keywords.html").read_text(),
    "https://www.ero.govt.nz/institution/54/synthetic-grammar-school",
    "2026-10-08T00:00:00Z",
)
assert all("999" not in row["source_url"] for row in kw_page["institutions"])
kw_reports = report_sections(kw_page)
assert len(kw_reports) == 1 and kw_reports[0]["school"] == "Synthetic Grammar School"
assert kw_reports[0]["published_on"] == "2026-05-14"
assert any("access denied" in s["text"] and "captcha" in s["text"] for s in kw_reports[0]["sections"])

for unclosed_html in (
    '<html><body><nav><input type="text"><ul><li>A<li>B</ul></nav><main><h1>Real School</h1><h2>School Evaluation Report</h2><p>14 May 2026</p><p>Real content</p></main></body></html>',
    '<html><body><form><input name="q"><br><p>Search<select><option>All<option>Primary</select></form><section><h1>Real School</h1><h2>School Evaluation Report</h2><p>14 May 2026</p><p>Real content</p></section></body></html>',
    '<html><body><nav><form><input name="q"></nav><main><h1>Real School</h1><h2>School Evaluation Report</h2><p>14 May 2026</p><p>Real content</p></main></body></html>',
):
    parsed_unclosed = parse_page(unclosed_html, "https://www.ero.govt.nz/institution/54/real-school", "2026-10-08T00:00:00Z")
    assert any("Real content" in s["text"] for s in parsed_unclosed["sections"])

for waf_html in (
    "<html><head><title>Access Denied</title></head><body><h1>Access Denied</h1><p>You don't have permission to access this resource.</p></body></html>",
    "<html><head><title>Security Check</title></head><body><h1>Security Check</h1><p>Please complete the CAPTCHA to continue.</p></body></html>",
    "<html><body><p>Please complete the captcha to continue.</p></body></html>",
):
    try:
        parse_page(waf_html, "https://www.ero.govt.nz/institution/54/example", "2026-10-08T00:00:00Z")
    except nzfetch.Blocked:
        pass
    else:
        raise AssertionError(f"genuine block page must raise nzfetch.Blocked: {waf_html!r}")

waf_cli_probe = subprocess.run(
    [
        sys.executable,
        "-c",
        (
            "import sys; from pathlib import Path; "
            f"S = Path({str(S)!r}); "
            "sys.path.insert(0, str(S / 'scripts')); "
            "import cli as ero_cli; "
            "ero_cli.resolve_institution_url = lambda *a, **k: 'https://www.ero.govt.nz/institution/54/example'; "
            "ero_cli.nzfetch.fetch_text = lambda *a, **k: '<html><head><title>Access Denied</title></head><body><h1>Access Denied</h1><p>No permission.</p></body></html>'; "
            "sys.argv = ['cli.py', 'latest', '54', '--json']; "
            "raise SystemExit(ero_cli.main())"
        ),
    ],
    capture_output=True,
    text=True,
    timeout=45,
    check=False,
)
assert waf_cli_probe.returncode == 4, (waf_cli_probe.returncode, waf_cli_probe.stderr)
assert json.loads(waf_cli_probe.stderr)["error"] == "blocked"

for empty_html in ("", "   ", "<html><body><p>No report here</p></body></html>"):
    try:
        parse_page(empty_html, "https://www.ero.govt.nz/institution/54/example", "2026-10-08T00:00:00Z")
    except ValueError:
        pass
    else:
        raise AssertionError(f"empty/unrecognisable HTML must raise ValueError: {empty_html!r}")
print("[PASS] fixture unclosed HTML5 nav/form tags, legitimate captcha/access-denied copy, and exit-4 WAF classification")

# Regression (Bug 4): school_id must not extract digits from school names, while still
# supporting numeric IDs, official ERO institution URLs, and stable report IDs.
for school_name in (
    "Room 12 School",
    "21st Century School",
    "St Mary's School (Year 1-8)",
    "54 Primary School",
    "https://example.com/institution/54/not-ero",
):
    assert school_id(school_name) is None, (school_name, school_id(school_name))

assert school_id("54") == "54"
assert school_id(" 280 ") == "280"
assert school_id("https://www.ero.govt.nz/institution/54/auckland-grammar-school") == "54"
assert school_id("https://ero.govt.nz/institution/54") == "54"
assert school_id("/institution/54/auckland-grammar-school") == "54"
assert school_id("54/2026-05-14:auckland-grammar-school") == "54"
assert school_id("54/date-unknown:school-report") == "54"

digit_name_payload = {
    "reportOrganisation": [
        {"name": "Room 12 School", "moeNumber": 4012, "moeNumberDisplay": "4012", "url": "/institution/4012/room-12-school"},
        {"name": "21st Century School", "moeNumber": 5021, "moeNumberDisplay": "5021", "url": "/institution/5021/21st-century-school"},
        {"name": "St Mary's School (Year 1-8)", "moeNumber": 3008, "moeNumberDisplay": "3008", "url": "/institution/3008/st-marys-school-year-1-8"},
        {"name": "Unrelated School 12", "moeNumber": 12, "moeNumberDisplay": "12", "url": "/institution/12/unrelated-12"},
    ]
}
assert [r["title"] for r in report_organisation_rows(digit_name_payload, "2026-10-08T00:00:00Z", "Room 12 School")] == ["Room 12 School"]
assert [r["title"] for r in report_organisation_rows(digit_name_payload, "2026-10-08T00:00:00Z", "21st Century School")] == ["21st Century School"]
assert [r["title"] for r in report_organisation_rows(digit_name_payload, "2026-10-08T00:00:00Z", "St Mary's School (Year 1-8)")] == ["St Mary's School (Year 1-8)"]
assert [r["title"] for r in report_organisation_rows(digit_name_payload, "2026-10-08T00:00:00Z", "12")] == ["Unrelated School 12"]

digit_search_probe = subprocess.run(
    [
        sys.executable,
        "-c",
        (
            "import sys; from pathlib import Path; "
            f"S = Path({str(S)!r}); "
            "sys.path.insert(0, str(S / 'scripts')); "
            "import cli as ero_cli; "
            "seen = []; "
            f"payload = {digit_name_payload!r}; "
            "ero_cli.fetch_reports_index = lambda term, **k: (seen.append(term) or payload); "
            "sys.argv = ['cli.py', 'search', 'Room 12 School', '--json']; "
            "rc = ero_cli.main(); "
            "assert seen == ['Room 12 School'], seen; "
            "raise SystemExit(rc)"
        ),
    ],
    capture_output=True,
    text=True,
    timeout=45,
    check=False,
)
assert digit_search_probe.returncode == 0, digit_search_probe.stderr
digit_search_env = json.loads(digit_search_probe.stdout)
assert [r["title"] for r in digit_search_env["data"]] == ["Room 12 School"]
assert "searchTerm=Room+12+School" in digit_search_env["source"]["url"]

digit_latest_probe = subprocess.run(
    [
        sys.executable,
        "-c",
        (
            "import sys; from pathlib import Path; "
            f"S = Path({str(S)!r}); "
            "sys.path.insert(0, str(S / 'scripts')); "
            "import cli as ero_cli; "
            "sys.argv = ['cli.py', 'latest', 'Room 12 School', '--json']; "
            "raise SystemExit(ero_cli.main())"
        ),
    ],
    capture_output=True,
    text=True,
    timeout=45,
    check=False,
)
assert digit_latest_probe.returncode == 2, (digit_latest_probe.returncode, digit_latest_probe.stderr)

report_id_probe = subprocess.run(
    [
        sys.executable,
        "-c",
        (
            "import sys; from pathlib import Path; "
            f"S = Path({str(S)!r}); "
            "sys.path.insert(0, str(S / 'scripts')); "
            "import cli as ero_cli; "
            "ero_cli.resolve_institution_url = lambda *a, **k: 'https://www.ero.govt.nz/institution/54/auckland-grammar-school'; "
            "ero_cli.nzfetch.fetch_text = lambda *a, **k: (S / 'tests/fixtures/institution.html').read_text(); "
            "sys.argv = ['cli.py', 'report', '54/2026-05-14:auckland-grammar-school', '--json']; "
            "raise SystemExit(ero_cli.main())"
        ),
    ],
    capture_output=True,
    text=True,
    timeout=45,
    check=False,
)
assert report_id_probe.returncode == 0, report_id_probe.stderr
assert json.loads(report_id_probe.stdout)["data"]["id"] == "54/2026-05-14:auckland-grammar-school"
print("[PASS] fixture strict school_id preserves school names with digits and supports numeric IDs, URLs, and report IDs")

run = subprocess.run([sys.executable, str(S / "scripts/cli.py"), "latest", "54", "--json"], capture_output=True, text=True, timeout=45, check=False)
if run.returncode == 0:
    out = json.loads(run.stdout)
    assert "/institution/54/" in out["source"]["url"] and out["data"]
    print("[PASS] live official ERO institution report")
elif run.returncode in {4, 5}:
    print(f"[SKIP] ERO blocked/unavailable: {run.stderr.strip()}")
else:
    print(run.stderr, file=sys.stderr)
    raise SystemExit(1)
