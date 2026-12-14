#!/usr/bin/env python3
"""Deterministic repository, source-parser and required-query-parameter contracts."""
import io
import json
import sys
import zipfile
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

S = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(S.parents[1] / "lib"))
from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402
from fenz_incidents import aggregate_annual, parse_incident_lines, parse_incidents  # noqa: E402

AT = "2026-10-08T00:00:00Z"


def test_source_fixtures():
    source = cli.incident_url("Wednesday", "1")
    rows = parse_incident_lines((S / "tests/fixtures/incidents-live-visible.txt").read_text().splitlines(), source, AT)
    assert len(rows) == 2
    assert rows[0]["incident_number"] == "F4558395"
    assert rows[1]["attending_stations_brigades"] == "Henderson, Te Atatu, Auckland City"
    assert rows[1]["call_type"] == "Sprinkler Investigation"
    assert all(row["latest_data"] == "2026-10-07" for row in rows)
    assert all(row["publisher"] == "Fire and Emergency New Zealand" and row["licence"] == "CC BY-NC-ND 4.0" for row in rows)
    assert parse_incidents((S / "tests/fixtures/incidents.html").read_text(), source, AT)[0]["call_type"] == "Structure fire"
    try:
        parse_incidents((S / "tests/fixtures/blocked-live.html").read_text(), source, AT)
    except ValueError:
        pass
    else:
        raise AssertionError("real challenge response must never parse as an empty successful feed")
    print("[PASS] fixture two real FENZ visible records, legacy HTML, licence, date and blocked response")


def test_request_contract():
    document = (S / "tests/fixtures/incidents.html").read_text()
    output = io.StringIO()
    with patch.object(sys, "argv", ["cli.py", "recent", "--day", "Wednesday", "--limit", "2", "--json"]), \
         patch.object(cli.nzfetch, "fetch_text", return_value=document) as fetch, redirect_stdout(output):
        assert cli.main() == 0
    assert [call.args[0] for call in fetch.call_args_list] == [cli.incident_url("Wednesday", region) for region in ("1", "2", "3")]
    assert all(call.kwargs["timeout"] == 10 for call in fetch.call_args_list)
    payload = json.loads(output.getvalue())
    assert len(payload["results"]) == 2 and payload["meta"]["publisher"] == "Fire and Emergency New Zealand"
    assert all("day=Wednesday&region=" in row["source_url"] for row in payload["results"])
    output = io.StringIO()
    with patch.object(sys, "argv", ["cli.py", "type", "Medical", "--day", "Wednesday", "--report-region", "north", "--json"]), \
         patch.object(cli.nzfetch, "fetch_text", return_value=document) as fetch, redirect_stdout(output):
        assert cli.main() == 0
    fetch.assert_called_once_with(cli.incident_url("Wednesday", "1"), timeout=10, allowed_hosts=cli.HOSTS)
    assert [row["call_type"] for row in json.loads(output.getvalue())["results"]] == ["Medical"]
    print("[PASS] contract required day and numeric region, all three regions, type filter and 10 s requests")


def test_http_400_is_a_failure():
    output = io.StringIO()
    with patch.object(sys, "argv", ["cli.py", "recent", "--day", "Wednesday", "--json"]), \
         patch.object(cli.nzfetch, "fetch_text", side_effect=cli.nzfetch.FetchError("HTTP 400: Bad Request")), redirect_stdout(output):
        assert cli.main() == 6
    assert json.loads(output.getvalue())["error"]["type"] == "schema_failure"
    print("[PASS] contract HTTP 400 remains a hard source failure, never an outage skip")


def test_incomplete_records():
    document = (S / "tests/fixtures/incomplete-synthetic.html").read_text()
    for command in (["recent"], ["incident", "F4557313"], ["region", "Auckland"], ["type", "Medical"]):
        output = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_text", return_value=document), redirect_stdout(output):
            assert cli.main([*command, "--day", "Monday", "--report-region", "north", "--json"]) == 0
        rows = json.loads(output.getvalue())["results"]
        if command[0] in {"recent", "incident"}:
            assert len(rows) == 1 and rows[0]["incident_number"] == "F4557313"
            assert rows[0]["location"] == rows[0]["call_type"] == ""
            assert rows[0]["incomplete_fields"] == ["location", "call_type"]
        else:
            assert rows == []
    try:
        parse_incidents(document.replace("05/10/2026 16:14:54", ""), cli.RECENT_URL, AT)
    except ValueError:
        pass
    else:
        raise AssertionError("date and time remains required")
    print("[PASS] fixture synthetic F4557313 shape keeps blank Location/Call Type and safe filters")


def test_error_envelopes():
    document = (S / "tests/fixtures/incidents.html").read_text()
    cases = [(cli.nzfetch.RateLimited("rate limited", retry_after="60"), 4, "blocked"),
             (cli.nzfetch.Blocked("blocked"), 4, "blocked"),
             (cli.nzfetch.FetchError("timeout"), 5, "upstream_unavailable"),
             (ValueError("bad schema"), 6, "schema_failure")]
    for exc, code, kind in cases:
        out, err = io.StringIO(), io.StringIO()
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[document, exc]), redirect_stdout(out), redirect_stderr(err):
            assert cli.main(["recent", "--day", "Saturday", "--json"]) == code
        payload = json.loads(out.getvalue())
        assert err.getvalue() == "" and payload["results"] == []
        assert payload["error"]["code"] == code and payload["error"]["type"] == kind
        assert payload["meta"]["source_url"] == cli.incident_url("Saturday", "2")
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert payload["error"]["retry_after"] == "60"
    for argv in (["recent", "--limit", "101"], ["recent", "--day", "Invalid"],
                 ["annual", "--year", "2026"], ["recent", "--limit", "x"]):
        out = io.StringIO()
        with redirect_stdout(out):
            assert cli.main([*argv, "--json"]) == 2
        payload = json.loads(out.getvalue())
        assert payload["error"]["type"] == "invalid_input" and payload["results"] == []
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=(S / "tests/fixtures/annual-resources.html").read_text()), redirect_stdout(out):
        assert cli.main(["annual", "--year", "2000-01", "--json"]) == 7
    assert json.loads(out.getvalue())["error"]["type"] == "unsupported_operation"
    print("[PASS] contract all-region failures are atomic with failed URL; errors and invalid input use stdout envelopes")


def test_published_slices_and_nz_day():
    for day in cli.DAYS:
        for region in cli.REPORT_REGIONS.values():
            url = urlparse(cli.incident_url(day, region))
            assert url.hostname == "www.fireandemergency.nz"
            assert parse_qs(url.query) == {"day": [day], "region": [region]}
    for day, region in (("2026-10-07", "1"), ("Wednesday", "north"), ("Wednesday", "0")):
        try:
            cli.incident_url(day, region)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid report slices must not reach the source")
    # In NZ these instants are Monday 00:30 NZDT and Monday 00:30 NZST.
    assert cli.default_report_day(datetime(2026, 10, 4, 11, 30, tzinfo=timezone.utc)) == "Sunday"
    assert cli.default_report_day(datetime(2026, 7, 5, 12, 30, tzinfo=timezone.utc)) == "Sunday"
    document = (S / "tests/fixtures/auckland-synthetic.html").read_text()
    for command in ("search", "region"):
        out = io.StringIO()
        with patch.object(cli, "default_report_day", return_value="Wednesday"), \
             patch.object(cli.nzfetch, "fetch_text", return_value=document) as fetch, redirect_stdout(out):
            assert cli.main([command, "Auckland", "--report-region", "north", "--json"]) == 0
        fetch.assert_called_once_with(cli.incident_url("Wednesday", "1"), timeout=10, allowed_hosts=cli.HOSTS)
        payload = json.loads(out.getvalue())
        assert len(payload["results"]) == 1 and payload["results"][0]["incident_number"] == "F9990001"
        assert payload["meta"]["latest_data"] == "2026-10-07"
        assert payload["meta"]["report_day"] == "Wednesday" and payload["meta"]["report_regions"] == ["north"]
        assert payload["results"][0]["report_region"] == "north"
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=document), redirect_stdout(out):
        assert cli.main(["region", "No Such Location", "--day", "Wednesday", "--report-region", "north", "--json"]) == 0
    payload = json.loads(out.getvalue())
    assert payload["results"] == [] and payload["meta"]["latest_data"] == "2026-10-07"
    print("[PASS] fixture Auckland query regression, 21 published report slices, NZST/NZDT rollover and scope provenance")


def test_search_matches_incident_fields_only():
    incidents_doc = (S / "tests/fixtures/incidents.html").read_text()
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=incidents_doc), redirect_stdout(out):
        assert cli.main(["search", "fire", "--day", "Wednesday", "--report-region", "north", "--json"]) == 0
    rows = json.loads(out.getvalue())["results"]
    assert [row["incident_number"] for row in rows] == ["F1234567"]
    assert rows[0]["call_type"] == "Structure fire"

    for metadata_term in ("Fire and Emergency", "fireandemergency.nz", "CC BY-NC-ND", "preliminary"):
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_text", return_value=incidents_doc), redirect_stdout(out):
            assert cli.main(["search", metadata_term, "--day", "Wednesday", "--report-region", "north", "--json"]) == 0
        assert json.loads(out.getvalue())["results"] == [], f"search must not match metadata term {metadata_term!r}"

    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=incidents_doc), redirect_stdout(out):
        assert cli.main(["search", "Hutt City", "--day", "Wednesday", "--report-region", "north", "--json"]) == 0
    assert [row["incident_number"] for row in json.loads(out.getvalue())["results"]] == ["F1234568"]

    akl_doc = (S / "tests/fixtures/auckland-synthetic.html").read_text()
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=akl_doc), redirect_stdout(out):
        assert cli.main(["search", "fire", "--day", "Wednesday", "--report-region", "north", "--json"]) == 0
    assert json.loads(out.getvalue())["results"] == []

    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=akl_doc), redirect_stdout(out):
        assert cli.main(["search", "Example Brigade", "--day", "Wednesday", "--report-region", "north", "--json"]) == 0
    assert [row["incident_number"] for row in json.loads(out.getvalue())["results"]] == ["F9990001"]
    print("[PASS] contract search matches incident fields only and excludes publisher/source metadata")


def test_trailing_footer_does_not_leak_into_blank_call_type():
    source = cli.incident_url("Wednesday", "1")
    table_html = """<!doctype html><html><body><main>
<table>
  <tr><th>Incident number</th><td>F9990010</td></tr>
  <tr><th>Date and time</th><td>07/10/2026 08:00:00</td></tr>
  <tr><th>Location</th><td>Auckland Central, Auckland</td></tr>
  <tr><th>Duration</th><td>00:10:00</td></tr>
  <tr><th>Attending Stations/Brigades</th><td>Auckland City</td></tr>
  <tr><th>Call Type</th><td>Structure fire</td></tr>
</table>
<table>
  <tr><th>Incident number</th><td>F9990011</td></tr>
  <tr><th>Date and time</th><td>07/10/2026 09:00:00</td></tr>
  <tr><th>Location</th><td>Henderson, Auckland</td></tr>
  <tr><th>Duration</th><td>00:05:00</td></tr>
  <tr><th>Attending Stations/Brigades</th><td>Henderson</td></tr>
  <tr><th>Call Type</th><td></td></tr>
</table>
<p>Back to incident reports</p>
</main>
<footer><p>Copyright Fire and Emergency New Zealand</p><a href="/contact">Contact us</a></footer>
</body></html>"""
    rows = parse_incidents(table_html, source, AT)
    assert len(rows) == 2
    assert rows[0]["call_type"] == "Structure fire" and rows[0]["incomplete_fields"] == []
    assert rows[1]["call_type"] == "" and rows[1]["incomplete_fields"] == ["call_type"]

    dl_html = """<!doctype html><html><body>
<dl>
  <dt>Incident number</dt><dd>F9990012</dd>
  <dt>Date and time</dt><dd>07/10/2026 10:00:00</dd>
  <dt>Location</dt><dd>&nbsp;</dd>
  <dt>Duration</dt><dd>00:01:00</dd>
  <dt>Attending Stations/Brigades</dt><dd>Example Station</dd>
  <dt>Call Type</dt><dd></dd>
</dl>
<footer><p>Contact us</p></footer>
</body></html>"""
    dl_rows = parse_incidents(dl_html, source, AT)
    assert len(dl_rows) == 1
    assert dl_rows[0]["location"] == "" and dl_rows[0]["call_type"] == ""
    assert dl_rows[0]["incomplete_fields"] == ["location", "call_type"]

    valid_last_html = """<!doctype html><html><body><main>
<table>
  <tr><th>Incident number</th><td>F9990013</td></tr>
  <tr><th>Date and time</th><td>07/10/2026 11:00:00</td></tr>
  <tr><th>Location</th><td>Auckland</td></tr>
  <tr><th>Duration</th><td>00:04:00</td></tr>
  <tr><th>Attending Stations/Brigades</th><td>Auckland City</td></tr>
  <tr><th>Call Type</th><td>Contact alarm</td></tr>
</table>
<p>Back to incident reports</p>
</main>
<footer><p>Contact us</p></footer>
</body></html>"""
    valid_rows = parse_incidents(valid_last_html, source, AT)
    assert len(valid_rows) == 1 and valid_rows[0]["call_type"] == "Contact alarm"

    div_html = """<!doctype html><html><body>
<div class="incident">
  <div class="label">Incident number</div><div class="value">F9990014</div>
  <div class="label">Date and time</div><div class="value">07/10/2026 12:00:00</div>
  <div class="label">Location</div><div class="value">Wellington</div>
  <div class="label">Call Type</div><div class="value"></div>
</div>
<div class="footer"><p>Contact us</p></div>
</body></html>"""
    div_rows = parse_incidents(div_html, source, AT)
    assert len(div_rows) == 1 and div_rows[0]["call_type"] == "" and div_rows[0]["incomplete_fields"] == ["call_type"]
    print("[PASS] contract trailing footer/nav does not leak into blank Call Type while preserving valid Call Types")


def test_annual_archive_csv_and_tsv_delimiters():
    csv_bytes = (
        'Exposure ID,Incident ID,Regional Council,Incident Type\n'
        '1,F100,Auckland,"Structure Fire, Residential"\n'
        '2,F100,Auckland,"Structure Fire, Residential"\n'
        '3,F101,Auckland,Vegetation Fire\n'
        '4,F102,Canterbury,Structure Fire\n'
    ).encode("utf-8")
    csv_zip = io.BytesIO()
    with zipfile.ZipFile(csv_zip, "w") as zf:
        zf.writestr("FENZ-Incident-Data-2024-25.csv", csv_bytes)
    zip_url = "https://www.fireandemergency.nz/assets/Documents/About-FENZ/Incident-data/FENZ-Incident-Data-2024-25.zip"
    csv_rows = aggregate_annual(csv_zip.getvalue(), zip_url, AT, "2024-25", region="Auckland")
    assert sum(row["exposures"] for row in csv_rows) == 3
    assert {row["incident_type"]: row["incidents"] for row in csv_rows} == {
        "Structure Fire, Residential": 1,
        "Vegetation Fire": 1,
    }

    csv_url = "https://www.fireandemergency.nz/assets/Documents/About-FENZ/Incident-data/FENZ-Incident-Data-2024-25.csv"
    direct_csv = aggregate_annual(csv_bytes, csv_url, AT, "2024-25", region="Canterbury")
    assert len(direct_csv) == 1 and direct_csv[0]["exposures"] == 1 and direct_csv[0]["incidents"] == 1

    tsv_bytes = (S / "tests/fixtures/annual.tsv").read_bytes()
    for ext in ("tsv", "tab", "txt"):
        tab_zip = io.BytesIO()
        with zipfile.ZipFile(tab_zip, "w") as zf:
            zf.writestr(f"FENZ-Incident-Data-2024-25.{ext}", tsv_bytes)
        tab_rows = aggregate_annual(tab_zip.getvalue(), zip_url, AT, "2024-25", region="Auckland")
        assert sum(row["exposures"] for row in tab_rows) == 3
        assert {row["incidents"] for row in tab_rows} == {1}

    for bad_body in (b"<html><body><h1>503 Service Unavailable</h1></body></html>", b""):
        try:
            aggregate_annual(bad_body, csv_url, AT, "2024-25")
        except ValueError:
            pass
        else:
            raise AssertionError("HTML error or empty annual payload must fail closed")

    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value="<html><body><h1>500 Internal Server Error</h1></body></html>"), \
         redirect_stdout(out):
        assert cli.main(["recent", "--day", "Wednesday", "--report-region", "north", "--json"]) == 6
    assert json.loads(out.getvalue())["error"]["type"] == "schema_failure"
    print("[PASS] contract annual .csv archive/direct files use comma delimiter, .tsv/.tab/.txt use tab, and bad payloads fail closed")


if __name__ == "__main__":
    status = run_contract_test(S)
    test_source_fixtures()
    test_request_contract()
    test_http_400_is_a_failure()
    test_incomplete_records()
    test_error_envelopes()
    test_published_slices_and_nz_day()
    test_search_matches_incident_fields_only()
    test_trailing_footer_does_not_leak_into_blank_call_type()
    test_annual_archive_csv_and_tsv_delimiters()
    raise SystemExit(status)
