#!/usr/bin/env python3
"""Check score components and confirm a historical season."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/matches.html").read_text(encoding="utf-8")


def fixture():
    labels, rows, skipped = cli.parse(PAGE, 1)
    assert not skipped and labels == ["Grand Final", "Round 7"]
    assert rows[0]["home"]["points"] == 43 and rows[0]["home"]["goals"] == 7
    assert rows[1]["result"] == "Match drawn" and rows[1]["away"]["behinds"] == 7


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture home scores and draw badges")
    result = cli.lookup(["10"])
    assert result["results"] and not result["meta"]["partial"], result.get("error", result["meta"])
    assert result["meta"]["year"] == 2025
    print("[PASS] live 2025 season", result["meta"]["total"])
