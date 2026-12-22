#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import cli  # noqa: E402
from contract_test import run_contract_test  # noqa: E402


def test_each_workbook_has_its_own_topic() -> None:
    """Regression: 'Children adopted' was listed as 'Protection Order applications'."""
    parser = cli.TableLinkParser()
    parser.feed((SKILL_DIR / "tests" / "fixtures" / "family-court-links.html").read_text(encoding="utf-8"))
    assert [(t["topic"], t["group"]) for t in parser.links] == [
        ("Family Court applications", "family-court"),
        ("Protection Order applications", "family-court"),
        ("Children adopted", "family-court"),
        ("Collections", "justice-services"),
    ], [t["topic"] for t in parser.links]
    assert "Children-adopted" in parser.links[2]["filename"]
    # Reworded link text must not fall back to the heading of the workbook before it.
    page = (SKILL_DIR / "tests" / "fixtures" / "family-court-links.html").read_text(encoding="utf-8")
    for wording in ("Download the children adopted data tables", "XLSX"):
        parser = cli.TableLinkParser()
        parser.feed(page.replace("View or download the children adopted data tables", wording))
        assert "Protection" not in parser.links[2]["topic"] and parser.links[2]["topic"], (wording, parser.links[2]["topic"])


if __name__ == "__main__":
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        raise SystemExit(rc)
    test_each_workbook_has_its_own_topic()
    print("[PASS] justice-data-nz workbook topics")
    raise SystemExit(0)
