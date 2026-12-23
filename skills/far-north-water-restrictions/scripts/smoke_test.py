#!/usr/bin/env python3
"""Check all eight supply entries before running a live probe."""
from datetime import datetime, timezone
from pathlib import Path

import cli

NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def fixture():
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/notices.html").read_text(encoding="utf-8")
    rows, meta = cli.parse(sample, NOW)
    assert len(rows) == 8 and rows[-2] == dict(supply="Ōmanaia-Rāwene", level=2, rule="Test rule G.")
    assert meta["latest_data"] == "2026-12-21T12:53:28+13:00"
    assert any("Conflicting source" in warning for warning in meta["warnings"])
    return sample


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture supply names, levels, dates and conflicting overview")
    result = cli.lookup(["--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] not in (4, 5):
            print("[FAIL]", error["message"])
            raise SystemExit(1)
        print("[SKIP]", error["message"])
    else:
        assert len(result["results"]) == result["meta"]["total"] == 8
        assert all(r["rule"] and 1 <= r["level"] <= 4 for r in result["results"])
        print("[PASS] live council supply notices", result["meta"]["latest_data"])
