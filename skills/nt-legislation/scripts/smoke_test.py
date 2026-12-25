#!/usr/bin/env python3
"""Check both tabs offline and the live default register."""
from pathlib import Path
import cli

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests/fixtures"
PAGE = (FIXTURES / "index.html").read_text()
REPEALED = (FIXTURES / "repealed.html").read_text()
DETAILS = (FIXTURES / "details.html").read_text()


def fixture():
    first, second = cli.parse(PAGE, "inforce")
    cli.details(DETAILS, first)
    assert first["agency"] == "Test & Sample" and first["reprint"] == "REPR002"
    assert first["pdf_url"].endswith("?id=10") and first["remarks"] is None
    assert second["letter"] == "S"
    a, b = cli.parse(REPEALED, "repealed")
    assert a["title"] == b["title"] and a["record_url"] is None
    print("[PASS] fixture both tabs and detail record")


if __name__ == "__main__":
    fixture()
    data = cli.lookup(["Tenancies"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(int(not skip))
    assert data["results"] and all("TENANCIES" in r["title"] for r in data["results"])
    print("[PASS] live NT Acts", data["meta"]["matched"], "of", data["meta"]["total_entries"])
