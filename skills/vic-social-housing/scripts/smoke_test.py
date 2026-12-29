#!/usr/bin/env python3
"""Check the two distinct register measures."""
import json
from pathlib import Path

import cli

FACTS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/counts.json").read_text())


def page():
    text = ""
    for kind in ("new", "transfer"):
        text += f"<h3>Applications by type — {kind} applications only</h3><table>"
        for name, value in zip(["", "Priority", "Register of interest", "Total"],
                               [FACTS["quarter"], *FACTS[kind]], strict=True):
            text += f"<tr><td>{name}</td><td>{value}</td></tr>"
        text += "</table>"
    return text + '<a href=/sites/default/files/2026-10/VHR%20location%20preferences.xlsx download></a></html>'


def fixtures():
    stamp, rows = cli.applications(page())
    assert stamp.isoformat() == "2026-09-01"
    assert [r["total"] for r in rows] == [57604, 11305]


def main():
    fixtures()
    print("[PASS] fixture statewide application types")
    data = cli.lookup(["--area", "Moyhu", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["meta"]["unit"] == "location preferences" and data["meta"]["areas_checked"] > 1
    assert data["results"][0]["waiting_list_area"] == "Moyhu"
    print("[PASS] live area", data["meta"]["latest_data"], data["results"][0]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
