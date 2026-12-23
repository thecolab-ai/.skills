#!/usr/bin/env python3
"""Check all templates offline before probing a live crossing."""
from datetime import datetime, timezone
from pathlib import Path

import cli

NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def fixture():
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    bay = (root / "bay.html").read_text(encoding="utf-8")
    hokianga = (root / "hokianga.html").read_text(encoding="utf-8")
    passenger, _, _ = cli.parse(bay, "paihia-russell", NOW)
    assert passenger["directions"][1]["times"]["Departures"][1] == "7:05am*"
    vehicle, _, _ = cli.parse(bay, "opua-okiato", NOW)
    assert vehicle["directions"][0]["last"] == "8:05pm Last ferry"
    row, _, warnings = cli.parse(hokianga, "rawene-narrows", NOW)
    assert any("12:00am" in item for item in warnings)
    assert len(row["fares"][1]["lines"]) == 3
    return bay, hokianga


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture three routes, times and price structure")
    result = cli.lookup(["rawene-narrows"])
    if "error" in result:
        error = result["error"]
        if error["code"] not in (4, 5):
            print("[FAIL]", error["message"])
            raise SystemExit(1)
        print("[SKIP]", error["message"])
    else:
        row, = result["results"]
        assert len(row["directions"]) == 2 and len(row["fares"]) == 2
        print("[PASS] live Hokianga timetable and fares", result["meta"]["latest_data"])
