#!/usr/bin/env python3
"""Check area schedules and one live clinic search."""
from pathlib import Path
import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/areas.html").read_text()


def fixture():
    stamp, rows = cli.parse(BODY)
    assert stamp == "2026-10-02" and len(rows) == 2
    assert rows[0]["area"] == "Whangārei" and "9am" in rows[0]["schedule"][1]
    assert "Times unknown" in rows[1]["warning"] and rows[1]["links"]


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run(["--search", "Dargaville"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"] and any("Dargaville" in row["area"] for row in result["results"])
    print("[PASS] Dargaville areas", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
