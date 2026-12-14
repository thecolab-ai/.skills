#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import json
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from contract_test import audit_skill  # noqa: E402
from medsafe_recalls import parse_detail, parse_results  # noqa: E402


def run_parser_tests() -> None:
    nested_detail_html = (
        "<table><tr><td>"
        "<table>"
        "<tr><th>Medsafe Reference</th><td>REF-1</td></tr>"
        "<tr><th>Brand</th><td>Actual Brand</td></tr>"
        "</table>"
        "<table>"
        "<tr><th>Brand</th><td>Unrelated</td></tr>"
        "</table>"
        "</td></tr></table>"
    )
    parsed = parse_detail(nested_detail_html, "https://example.invalid", "test")
    if parsed.get("medsafe_reference") != "REF-1" or parsed.get("brand") != "Actual Brand":
        raise AssertionError(f"sibling nested tables leaked across detail table: {parsed}")

    nested_results_html = (
        "<table><tr><td>"
        "<table>"
        "<tr><th>Date</th><th>Brand Name</th><th>Recall Action</th></tr>"
        '<tr><td>7/7/2026</td><td><a href="RecallDetail.asp?ID=37032">NextPhase Y connectors</a></td><td>Update IFU</td></tr>'
        "</table>"
        "<table>"
        "<tr><td>Footer note</td></tr>"
        "</table>"
        "</td></tr></table>"
    )
    rows = parse_results(nested_results_html, "https://www.medsafe.govt.nz/hot/Recalls/RecallSearch.asp", "test")
    if len(rows) != 1 or rows[0]["id"] != "37032":
        raise AssertionError(f"nested results table failed isolation: {rows}")


def main() -> int:
    result = audit_skill(SKILL_DIR)
    try:
        run_parser_tests()
    except (AssertionError, Exception) as exc:
        result["ok"] = False
        result["errors"].append(f"parser contract failed: {type(exc).__name__}: {exc}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
