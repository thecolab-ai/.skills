#!/usr/bin/env python3
"""Check hub hours, contacts and notices."""
from pathlib import Path
import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/hubs.html").read_text()


def fixture():
    stamp, hours, notices, rows = cli.parse(BODY)
    assert stamp == "2026-12-18" and len(rows) == 5
    assert "8:20am to 4pm" in hours and "11 January 2027" in notices[0]
    assert "18th January 2027" in notices[1]
    assert rows[3]["phone"] == "0800 825 583" and rows[3]["opening"] == "Opening January 19th"


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run(["--search", "Porirua"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"] and any(row["area"] == "Porirua" for row in result["results"])
    print("[PASS] Porirua hubs", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
