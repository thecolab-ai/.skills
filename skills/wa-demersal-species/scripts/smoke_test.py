#!/usr/bin/env python3
"""Check reduced markup, then all published species rows."""
from datetime import date
import json
from pathlib import Path

import cli

ROW = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())["row"]


def page(rows=ROW):
    return ('<html><meta property="article:modified_time" content="2025-08-26T03:30:24.000+00:00">'
            '<h2>West Coast demersal scalefish recreational fishing dates</h2>'
            '<p>Boat-based recreational fishing for demersal scalefish will remain closed until Spring 2029.</p>'
            '<table><thead><tr><td><p>Key species or group</p></td><td><p>Additional species</p></td></tr>'
            f'</thead><tbody>{rows}</tbody></table><p>*Additional species in the West Coast bioregion.</p></html>')


def fixture():
    rows, meta = cli.parse(page(), date(2026, 12, 1))
    row, = rows
    assert row["qualification"] == "Family Example (excluding striped fish)"
    assert row["additional_species"] == ["Including:", "blue fish", "yellow fish."]
    assert meta["family_note"] and not meta["partial"]


if __name__ == "__main__":
    fixture()
    print("[PASS] reduced species group")
    data = cli.lookup([])
    if "error" in data and data["error"]["code"] in (4, 5):
        print("[SKIP]", data["error"]["message"])
    else:
        assert "error" not in data, data.get("error")
        meta = data["meta"]
        assert meta["total"] == len(data["results"]) > 0 and not meta["skipped"]
        assert any(row["additional_species"] for row in data["results"])
        print("[PASS]", meta["total"], "groups", meta["latest_data"])
