#!/usr/bin/env python3
"""Deterministic repository and parser contract test for pharmac-schedule-nz."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402
from pharmac_schedule import parse_schedule  # noqa: E402


MULTI_SCOPE_XML = b"""<?xml version="1.0"?>
<Schedule xmlns="http://schedule.pharmac.govt.nz/2006/07/Schedule#">
  <Front>
    <Title>Pharmaceutical Schedule</Title>
    <Edition>December 2026</Edition>
    <Published>2026-12-01</Published>
    <Volume>33</Volume>
  </Front>
  <Section ID="B">
    <Name>Community Pharmaceuticals</Name>
    <ATC1>
      <Chemical ID="C1">
        <Name>Omeprazole</Name>
        <Formulation ID="F1">
          <Name>Powder</Name>
          <Rule Attribute="Subsidy" Type="Special" href="SA2001">
            <Request code="SA2001">Special Authority for powder only.</Request>
          </Rule>
          <Brand ID="B1">
            <Name>PowderBrand</Name>
            <Pack ID="P1001"><Quantity>1</Quantity><Subsidy>10.00</Subsidy><Price>10.00</Price></Pack>
          </Brand>
        </Formulation>
        <Formulation ID="F2">
          <Name>Cap 20 mg</Name>
          <Brand ID="B2">
            <Name>CapBrandA</Name>
            <Pack ID="P2001"><Quantity>90</Quantity><Subsidy>2.00</Subsidy><Price>2.00</Price></Pack>
            <Pack ID="P2002">
              <Quantity>500</Quantity><Subsidy>9.00</Subsidy><Price>9.00</Price>
              <Rule Attribute="Subsidy" Type="Special" href="SA2002">
                <Request code="SA2002">Hospital pack only.</Request>
              </Rule>
            </Pack>
          </Brand>
          <Brand ID="B3">
            <Name>CapBrandB</Name>
            <Rule Attribute="Subsidy" Type="Special" href="SA2003">
              <Request code="SA2003">Brand B only.</Request>
            </Rule>
            <Pack ID="P3001"><Quantity>90</Quantity><Subsidy>2.50</Subsidy><Price>2.50</Price></Pack>
          </Brand>
        </Formulation>
      </Chemical>
    </ATC1>
  </Section>
</Schedule>
"""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def run_parser_tests() -> None:
    _meta, rows = parse_schedule(
        MULTI_SCOPE_XML,
        "https://schedule.pharmac.govt.nz/pub/schedule/archive/Schedule_2026-12.xml",
        "2026-12-14T00:00:00Z",
    )
    by_id = {row["id"]: row for row in rows}
    require(set(by_id) == {"P1001", "P2001", "P2002", "P3001"}, f"unexpected pack IDs: {set(by_id)}")

    # 1. Formulation F1 rule must NOT leak onto sibling Formulation F2's unrestricted pack P2001.
    require(
        by_id["P1001"]["special_authority_codes"] == ["SA2001"],
        f"P1001 codes wrong: {by_id['P1001']['special_authority_codes']}",
    )
    require(
        by_id["P2001"]["special_authority_codes"] == [],
        f"unrestricted P2001 leaked sibling Special Authorities: {by_id['P2001']['special_authority_codes']}",
    )
    require(
        by_id["P2001"]["restrictions"] == [],
        f"unrestricted P2001 leaked sibling restrictions: {by_id['P2001']['restrictions']}",
    )

    # 2. Pack-level rule on P2002 applies only to P2002, not sibling P2001.
    require(
        by_id["P2002"]["special_authority_codes"] == ["SA2002"],
        f"pack-level SA2002 missing on P2002: {by_id['P2002']['special_authority_codes']}",
    )

    # 3. Brand-level rule on B3 applies only to P3001, not sibling brand B2.
    require(
        by_id["P3001"]["special_authority_codes"] == ["SA2003"],
        f"brand-level SA2003 wrong on P3001: {by_id['P3001']['special_authority_codes']}",
    )

    # 4. Dated archive filename Schedule_2026-12-01.xml must preserve the -01 suffix when fetching.
    fetched_urls: list[str] = []

    def fake_fetch_bytes(url, **kwargs):
        fetched_urls.append(url)
        return MULTI_SCOPE_XML, "application/xml", url

    with mock.patch.object(cli.nzfetch, "fetch_text", return_value='<a href="Schedule_2026-12-01.xml">Dec</a>'):
        with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes):
            version, _m, _r = cli.fetch_version()
    require(version == "2026-12-01", f"dated archive suffix stripped: {version!r}")
    require(
        fetched_urls == ["https://schedule.pharmac.govt.nz/pub/schedule/archive/Schedule_2026-12-01.xml"],
        f"wrong XML URL fetched: {fetched_urls!r}",
    )

    # 5. Search helper must not match provenance/schema boilerplate like 'schedule', 'https', or 'effective_date_source'.
    require(hasattr(cli, "record_matches"), "cli.record_matches helper missing")
    require(not cli.record_matches(by_id["P2001"], "schedule"), "search matched provenance URL 'schedule'")
    require(not cli.record_matches(by_id["P2001"], "https"), "search matched provenance URL 'https'")
    require(not cli.record_matches(by_id["P2001"], "effective_date_source"), "search matched schema key 'effective_date_source'")
    require(cli.record_matches(by_id["P2001"], "omeprazole"), "search failed to match chemical name")
    require(cli.record_matches(by_id["P1001"], "sa2001"), "search failed to match Special Authority code")


def run_warning_tests() -> None:
    """Empty, cut-short and not-yet-effective answers must say so."""
    args = SimpleNamespace(command="device", limit=20)
    current = {"edition": "July 2026", "published": "2026-07-01"}
    empty = " ".join(cli.result_warnings(args, current, 0))
    require("not proof that something is unfunded" in empty, "empty result did not say what it means")
    require("use search to find them" in empty, "empty device result did not point to search")
    require("not medical advice" in empty, "medical advice notice missing")
    args.command = "search"
    require("Showing 20 of 21 matches" in " ".join(cli.result_warnings(args, current, 21)), "cut-short result not reported")
    future = {"edition": "January 2999", "published": "2999-01-01"}
    require("takes effect on 2999-01-01" in " ".join(cli.result_warnings(args, future, 1)), "future edition not reported")
    require("takes effect" not in " ".join(cli.result_warnings(args, current, 1)), "current edition reported as future")


def main() -> int:
    result = audit_skill(SKILL_DIR)
    try:
        run_parser_tests()
        run_warning_tests()
    except AssertionError as exc:
        result["ok"] = False
        result["errors"].append(f"parser contract failed: {exc}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
