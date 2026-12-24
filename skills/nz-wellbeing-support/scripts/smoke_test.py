#!/usr/bin/env python3
"""Check embedded map and one live service filter."""
from pathlib import Path
import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/map.html").read_text()


def fixture():
    stamp, rows = cli.parse(BODY)
    assert stamp == "2026-07-22" and len(rows) == 4
    assert rows[0]["address"] is None and rows[0]["details"].startswith("Mobile")
    assert rows[2]["types"] == ["Kaupapa Māori"]


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run(["--type", "pacific"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"] and all("Pacific" in row["types"] for row in result["results"])
    print("[PASS] live Pacific listings", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
