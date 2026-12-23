#!/usr/bin/env python3
"""Check the directory structure offline and read one public page."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/cards.html").read_text(encoding="utf-8")


def check_fixture():
    first, second = cli.parse(SAMPLE)
    assert first["pickup"] and first["drop_off"]
    assert first["name"].endswith("Furniture & Homeware")
    assert second["notices"] == ["Relocation"]
    assert second["pickup"] is None and second["drop_off"] is None


def main():
    check_fixture()
    print("[PASS] fixture labels, hidden card and notice")
    result = cli.lookup([])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and len(rows) == result["meta"]["total"]
    assert any(r["pickup"] for r in rows) and any(r["drop_off"] for r in rows)
    print(f"[PASS] live directory count and service labels for {len(rows)} shops")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
