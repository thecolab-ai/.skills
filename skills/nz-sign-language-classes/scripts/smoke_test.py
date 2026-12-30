#!/usr/bin/env python3
"""Check NZSL class cards and pagination."""
from pathlib import Path
import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/classes.html").read_text()


def fixture():
    total, rows = cli.parse(BODY, 1)
    assert total == 2 and rows[0]["cost"] is None and rows[0]["dates"] is None
    assert "Midnight placeholder, times unknown" in rows[0]["warnings"]
    assert "Different start and end weekdays" in rows[1]["warnings"] and rows[1]["cost"] == "$120"


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run(["--search", "NZSL"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["meta"]["paging_complete"]
    if not result["results"]:
        assert result["meta"]["listed"] == 0 and "No classes listed" in result["meta"]["notice"]
    print("[PASS] live NZSL classes", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
