#!/usr/bin/env python3
"""Check party changes offline and an Australian Senate roster live."""
from datetime import date
from pathlib import Path
import xml.etree.ElementTree as ET

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "members.xml"


def roster(senate=False):
    root = ET.parse(SAMPLE).getroot()
    template = root[1].attrib.copy()
    if senate:
        root.clear()
        template["house"] = "senate"
        areas = [state for state, total in cli.SEATS.items() for _ in range(total)]
    else:
        areas = [f"Seat {i}" for i in range(149)]
    for i, area in enumerate(areas):
        ET.SubElement(root, "member", dict(template, id=str(i), division=area, lastname=f"Test{i}"))
    return ET.tostring(root)


def check_fixture():
    rows, skipped, issues = cli.parse(roster(), "house", date(2026, 12, 15))
    assert not skipped and not issues
    assert len(rows) == 150
    assert rows[0]["entry_reason"] == "changed_party" and rows[0]["entry_from"] == "2025-12-08"
    assert rows[0]["party"] == "Example party"
    rows, skipped, issues = cli.parse(roster(True), "senate", date(2026, 12, 15))
    assert len(rows) == 76 and not skipped and not issues


def main():
    check_fixture()
    print("[PASS] fixture: roster coverage and changed party")
    data = cli.run(["senate", "NSW"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    meta = data["meta"]
    count = len(data["results"])
    assert 0 < count <= 12 and count <= meta["total"] <= 76
    if count < 12 or meta["total"] < 76:
        assert meta["partial"] and meta["warnings"]
    assert all(r["division"] == "NSW" and r["party"] for r in data["results"])
    print(f"[PASS] live: {count} NSW senators, file modified", meta["latest_data"])
    for warning in meta["warnings"]:
        print("Warning:", warning)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
