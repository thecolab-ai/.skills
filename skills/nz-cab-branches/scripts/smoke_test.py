#!/usr/bin/env python3
"""Check CAB directory and closure notices."""
from pathlib import Path
import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text()


def fixture():
    import json
    rows = cli.parse(json.loads(BODY))
    assert len(rows) == 2 and rows[0]["phone"] is None
    assert rows[0]["edited"].startswith("2026-01-05")
    assert rows[1]["hours_notice"].startswith("CLOSING") and "Normal hours:" in rows[1]["hours_notice"]


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run(["--search", "Rangiora"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"] and any("Rangiora" in r["address"] for r in result["results"])
    print("[PASS] live Rangiora", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
