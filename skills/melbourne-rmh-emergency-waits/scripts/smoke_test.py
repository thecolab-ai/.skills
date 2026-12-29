#!/usr/bin/env python3
"""Check one snapshot and a live dashboard update."""
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/dashboard.html").read_text(encoding="utf-8")


def fixture():
    updated, row = cli.parse(PAGE)
    assert updated.isoformat() == "2026-12-20T13:15:00+11:00"
    assert row == dict(estimated_wait="01 hr 05 min - 03 hr 30 min",
                       patients_waiting=10, patients_being_treated=30)


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture dashboard")
    result = cli.lookup([])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live network error:", result["error"]["message"])
        raise SystemExit(0)
    assert result["results"] and result["meta"]["latest_data"], result.get("error")
    assert result["results"][0]["patients_waiting"] >= 0
    print("[PASS] live dashboard", result["meta"]["latest_data"])
