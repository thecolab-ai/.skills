#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import importlib.util
import sys
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_mod(name: str, filename: str):
    path = Path(__file__).resolve().parent / filename
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_normalise_row_handles_trimmed_and_padded_headers() -> None:
    cli = _load_mod("healthcert_contract_cli", "cli.py")
    trimmed = cli.normalise_row(
        {
            "Premises Name": "Harbour View Rest Home",
            "Service Types": "Rest home care",
            "Total Beds": "30",
            "Premises Address": "12 Wharf Rd",
            "Premises Address Town/City": "Wellington",
            "DHB Name": "Capital and Coast",
            "Legal Entity Website": "https://example.org",
            "Legal Name": "Harbour Care Ltd",
        }
    )
    assert trimmed["premises_address"]["street"] == "12 Wharf Rd", f"trimmed header dropped: {trimmed}"
    assert trimmed["premises_address"]["town_city"] == "Wellington"
    assert trimmed["district_health_board"] == "Capital and Coast"
    assert trimmed["legal_entity_website"] == "https://example.org"

    padded = cli.normalise_row(
        {
            "Premises Name": "Harbour View Rest Home",
            " Premises Address": "12 Wharf Rd",
            " DHB Name": "Capital and Coast",
            "Legal Name": "Harbour Care Ltd",
        }
    )
    assert padded["premises_address"]["street"] == "12 Wharf Rd"
    assert padded["district_health_board"] == "Capital and Coast"


def test_facility_parser_skips_script_style_and_handles_colons() -> None:
    cli = _load_mod("healthcert_contract_cli", "cli.py")
    sample_html = """
    <html>
      <head>
        <style>.hidden { content: "Address: Fake St Total beds: 999"; }</style>
        <script>var note = "corrective action fake script";</script>
      </head>
      <body>
        <h1>Harbour View Rest Home</h1>
        <h2>Premise details</h2>
        <p>Address: 12 Wharf Rd, Wellington</p>
        <p>Total beds: 30</p>
        <p>Service types: Rest home care</p>
        <h2>Certification/licence details</h2>
        <p>Certification/licence name: Harbour View</p>
        <p>Current auditor: DAA Group</p>
        <p>End date of current certificate/licence: 31-12-2027</p>
        <p>Certification period: 36 months</p>
        <h2>Provider details</h2>
        <p>Provider name: Harbour Care Ltd</p>
        <p>Street address: 12 Wharf Rd</p>
        <p>Postal address: PO Box 100</p>
        <h2>Audit reports</h2>
      </body>
    </html>
    """
    parser = cli.FacilityParser(cli.FACILITY_BASE + "harbour-view-rest-home")
    parser.feed(sample_html)
    parser.close()
    premise = parser.sections["premise_details"]
    assert premise.get("address") == "12 Wharf Rd, Wellington", f"colon leak/mismatch: {premise}"
    assert premise.get("total_beds") == "30", f"colon mismatch: {premise}"
    assert premise.get("service_types") == "Rest home care", f"colon mismatch: {premise}"
    assert parser.corrective_action_note is None, "script text leaked into corrective_action_note"


def test_fetch_bytes_passes_allowed_hosts() -> None:
    cli = _load_mod("healthcert_contract_cli", "cli.py")
    with mock.patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"ok", "text/plain", cli.CSV_URL)) as mocked:
        cli.fetch_bytes(cli.CSV_URL, timeout=5)
    kwargs = mocked.call_args.kwargs
    assert "allowed_hosts" in kwargs and "www.health.govt.nz" in kwargs["allowed_hosts"], (
        f"fetch_bytes omitted allowed_hosts: {kwargs}"
    )


def test_smoke_does_not_skip_upstream_schema() -> None:
    smoke_src = (Path(__file__).resolve().parent / "smoke_test.py").read_text(encoding="utf-8")
    assert '"upstream_schema"' not in smoke_src and "'upstream_schema'" not in smoke_src, (
        "smoke_test.py must not treat upstream_schema as an outage SKIP"
    )


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    test_normalise_row_handles_trimmed_and_padded_headers()
    test_facility_parser_skips_script_style_and_handles_colons()
    test_fetch_bytes_passes_allowed_hosts()
    test_smoke_does_not_skip_upstream_schema()
    print("[PASS] contract healthcert-rest-homes-nz CSV headers, HTML parser, allowed_hosts, and smoke gate")
    raise SystemExit(0)
