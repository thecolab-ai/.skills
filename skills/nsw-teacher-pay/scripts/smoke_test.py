#!/usr/bin/env python3
"""Replay the salary guide and check live coverage."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/scales.html").read_text()


def fixture():
    rows, m = cli.parse(PAGE, cli.datetime.fromisoformat("2026-12-23T12:00:00+11:00"))
    assert not m["partial"] and m["total"] == 15 and not m["stale_warning"]
    assert rows[0] == dict(role="Step 1 Graduate Teacher (Year 1)", amount_aud="92882", per="year")
    assert rows[-1] == dict(role="Casual Teacher 3", amount_aud="599.85", per="day")


def main():
    fixture()
    print("[PASS] fixture: annual and casual")
    data = cli.run([])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = data["meta"]
    assert m["returned"] + m["skipped_count"] == m["total"] and m["returned"]
    print("[PASS] live:", m["latest_data"], m["total"], "source rows,", m["skipped_count"], "skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
