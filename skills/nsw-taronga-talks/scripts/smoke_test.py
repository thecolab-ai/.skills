#!/usr/bin/env python3
"""Check reduced markup, both live schedules and Sydney exceptions."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def page(rows, zoo="dubbo", extra=""):
    table = "<table><tbody>" + rows + "</tbody></table>"
    return (f'<html><link rel="canonical" href="{cli.BASE}{cli.PATHS[zoo]}" />'
            '<script>{"heading":"View the timetable", "content": ' + json.dumps(table)
            + "}</script>" + extra + "</html>")


def fixture():
    item, = cli.parse(page(SAMPLE["row"]), "dubbo")
    assert item["time"] == "9 - 9.15am" and item["map_reference"] == "Map ref 22A"
    assert item["restriction"] == "Mon & Fri only" and item["activity"] == "Example feed"
    assert cli.presentation(SAMPLE["show"], cli.SHOWS[0])["condition"] == "Additional holiday show"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture times and exceptions")
    for zoo in cli.PATHS:
        data = cli.lookup([zoo])
        if "error" in data and data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
            break
        assert "error" not in data, data.get("error")
        rows = data["results"]
        assert data["meta"]["total"] == len(rows) > 0
        assert all(r["time"] and r["activity"] and r["map_url"] for r in rows)
        if zoo == "sydney":
            assert any(r["presentation"] for r in rows)
        print("[PASS]", zoo, len(rows), "timetable rows")
