#!/usr/bin/env python3
"""Check reduced fee rows, then a public stay page and its directory."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
CARD, PANEL = SAMPLE["card"], SAMPLE["panel"]


def page(body=CARD, name="Where to stay"):
    return f"<html><h1>{name}</h1>{body}<p>Last modified 1/01/2026 9:50 AM<p></html>"


def fixture():
    rows, skipped, modified = cli.directory(page())
    assert len(rows) == 1 and not skipped and modified.endswith("+11:00")
    info = cli.details(page(PANEL, "Sample Huts"), rows[0]["name"])
    assert info["site_types"] == ["Hut"] and info["bookings"] == "Required"
    assert info["fees"] == "Berth size | Per night\nSmall | $12\nLimited season"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture reduced fee table")
    data = cli.lookup(["Waldheim", "--details"])
    if "error" in data and data["error"]["code"] in (4, 5):
        print("[SKIP]", data["error"]["message"])
    else:
        assert "error" not in data, data.get("error")
        row, = data["results"]
        assert row["fees"] and row["bookings"] and row["modified"]
        assert not data["meta"]["partial"]
        print("[PASS] live", row["name"], "from", data["meta"]["total"], "listings")
