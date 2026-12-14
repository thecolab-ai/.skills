#!/usr/bin/env python3
"""Deterministic repository contract test for ombudsman-nz."""
from __future__ import annotations

import importlib.util
import io
import json
import sys
import zipfile
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402


def _load_cli():
    spec = importlib.util.spec_from_file_location("ombudsman_nz_cli_contract", SKILL_DIR / "scripts" / "cli.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_xlsx(rel_target: str, rows: list[tuple[str, str]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "xl/workbook.xml",
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="OIA" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Target="{rel_target}"/></Relationships>',
        )
        xml_rows = [
            '<row r="1"><c r="A1" t="inlineStr"><is><t>Agency</t></is></c>'
            '<c r="B1" t="inlineStr"><is><t>Received</t></is></c></row>'
        ]
        for idx, (agency, count) in enumerate(rows, start=2):
            xml_rows.append(
                f'<row r="{idx}"><c r="A{idx}" t="inlineStr"><is><t>{agency}</t></is></c>'
                f'<c r="B{idx}"><v>{count}</v></c></row>'
            )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            "<sheetData>" + "".join(xml_rows) + "</sheetData></worksheet>",
        )
    return buf.getvalue()


def _run_parser_contracts() -> tuple[int, list[str]]:
    cli = _load_cli()
    assertions = 0
    errors: list[str] = []

    def check(cond: bool, msg: str) -> None:
        nonlocal assertions
        assertions += 1
        if not cond:
            errors.append(msg)

    # 1. Leading-slash XLSX target "/xl/worksheets/sheet1.xml" must not become "xl/xl/..."
    abs_xlsx = _make_xlsx("/xl/worksheets/sheet1.xml", [("Alpha Agency", "5"), ("Zeta Ministry", "12")])
    sheets, count = cli.parse_xlsx_file(abs_xlsx, None, max_rows=10)
    check(count == 1 and len(sheets) == 1 and len(sheets[0]["rows"]) == 2,
          f"parse_xlsx_file dropped /xl/... target: count={count} sheets={sheets}")
    # Neighbouring valid relative target "worksheets/sheet1.xml"
    rel_xlsx = _make_xlsx("worksheets/sheet1.xml", [("Alpha Agency", "5")])
    rel_sheets, rel_count = cli.parse_xlsx_file(rel_xlsx, None, max_rows=10)
    check(rel_count == 1 and len(rel_sheets[0]["rows"]) == 1, "relative worksheets/sheet1.xml failed")

    # 2. Agency filter must run BEFORE --limit truncation
    many_rows = [(f"Agency {i:02d}", str(i)) for i in range(1, 10)] + [("Ministry of Health", "99")]
    big_xlsx = _make_xlsx("worksheets/sheet1.xml", many_rows)
    orig_fetch_bytes = cli.fetch_bytes
    cli.fetch_bytes = lambda url, timeout=30: (big_xlsx, url, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    try:
        args = cli.build_parser().parse_args(["complaints", "--act", "OIA", "--agency", "Health", "--limit", "2", "--json"])
        matches = [
            {
                "resource_title": "OIA 2026-H1",
                "resource_url": "https://www.ombudsman.parliament.nz/resources/oia-2026-h1",
                "dataset_files": [
                    {
                        "source_url": "https://www.ombudsman.parliament.nz/sites/default/files/oia.xlsx",
                        "format": "XLSX",
                        "act": "OIA",
                        "kind": "received",
                        "period": "2026-H1",
                    }
                ],
            }
        ]
        payload = cli.parse_complaint_payload(args, matches)
        found_rows = payload["matches"][0]["tables"][0]["rows"]
        check(len(found_rows) == 1 and found_rows[0].get("Agency") == "Ministry of Health",
              f"agency filter ran after --limit truncation: got {found_rows!r}")
    finally:
        cli.fetch_bytes = orig_fetch_bytes

    # 3. discover_complaint_resources must NOT swallow UpstreamUnavailable into empty success
    orig_discover_cats = cli.discover_categories
    orig_discover_pubs = cli.discover_publications
    orig_detail = cli.parse_resource_detail
    cli.discover_categories = lambda timeout: {"complaints data": "1989"}
    cli.discover_publications = lambda **kw: [
        {"title": "OIA complaints", "source_url": "https://www.ombudsman.parliament.nz/resources/oia", "category": [], "published_at": None, "snippet": ""}
    ]
    cli.parse_resource_detail = lambda url, timeout: (_ for _ in ()).throw(
        cli.UpstreamUnavailable("blocked 403", source_url=url, code="upstream_blocked")
    )
    try:
        try:
            cli.discover_complaint_resources(query="OIA", period=None, act="OIA", kind_filter="all", timeout=10, max_pages=1, limit=5)
            check(False, "discover_complaint_resources swallowed UpstreamUnavailable into empty list")
        except cli.UpstreamUnavailable:
            check(True, "discover_complaint_resources propagates UpstreamUnavailable")
    finally:
        cli.discover_categories = orig_discover_cats
        cli.discover_publications = orig_discover_pubs
        cli.parse_resource_detail = orig_detail

    # 4. Taxonomy regex in parse_resource_detail must stay bounded inside field--name-field-resource-type
    detail_html = (
        '<span lang="en" class="page-header">Sample Resource</span>'
        '<div class="field--name-field-resource-type">'
        '<div class="field--item"><a href="/taxonomy/term/74">Case notes</a></div>'
        '<div class="field--item"><a href="/taxonomy/term/99">OIA</a></div>'
        '</div>'
        '<footer class="site-footer"><a href="/taxonomy/term/555">Unrelated Footer Term</a></footer>'
    )
    orig_fetch_text = cli.fetch_text
    cli.fetch_text = lambda url, timeout=30: (detail_html, url)
    try:
        parsed = cli.parse_resource_detail("https://www.ombudsman.parliament.nz/resources/sample", timeout=10)
        check(parsed["category"] == ["Case notes", "OIA"],
              f"taxonomy extraction wrong (expected ['Case notes', 'OIA']): {parsed['category']!r}")
    finally:
        cli.fetch_text = orig_fetch_text

    # Also test empty field--name-field-resource-type does not bleed into footer taxonomy link
    empty_cat_html = (
        '<h1>No Category Resource</h1>'
        '<div class="field--name-field-resource-type"></div>'
        '<footer><a href="/taxonomy/term/555">Footer Leak</a></footer>'
    )
    cli.fetch_text = lambda url, timeout=30: (empty_cat_html, url)
    try:
        parsed_empty = cli.parse_resource_detail("https://www.ombudsman.parliament.nz/resources/empty", timeout=10)
        check(parsed_empty["category"] == [],
              f"taxonomy regex bled past field--name-field-resource-type into footer: {parsed_empty['category']!r}")
    finally:
        cli.fetch_text = orig_fetch_text

    return assertions, errors


def main() -> int:
    result = audit_skill(SKILL_DIR)
    extra_assertions, extra_errors = _run_parser_contracts()
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + extra_assertions
    result["checks"].append("parser_contract")
    result["errors"].extend(extra_errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
