#!/usr/bin/env python3
"""Check reduced listings and the full public show list."""
from datetime import date
import json
from pathlib import Path

import cli

CARD = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())["card"]


def page(all_cards=CARD, comedy=CARD, music=CARD):
    groups = [("all-categories", "All Categories", all_cards), ("comedy", "Comedy", comedy),
              ("popular-music", "Popular Music", music)]
    options = "".join(f'<option value="whatson-{key}">{name}</option>' for key, name, _ in groups)
    lists = "".join(f'<ul id="whatson-{key}" class="row">{cards}</ul>' for key, _, cards in groups)
    return "<html><select>" + options + "</select>" + lists + "</html>"


def fixture():
    rows, skipped, categories = cli.parse(page(), date(2026, 12, 1))
    row, = rows
    assert row["title"] == "Light & Shade" and row["button"] == "CANCELLED"
    assert row["categories"] == categories == ["Comedy", "Popular Music"]
    assert row["start"] == "2027-04-30" and row["end"] == "2027-05-01" and not skipped


if __name__ == "__main__":
    fixture()
    print("[PASS] reduced calendar")
    data = cli.lookup([])
    if "error" in data and data["error"]["code"] in (4, 5):
        print("[SKIP]", data["error"]["message"])
    else:
        assert "error" not in data, data.get("error")
        rows = data["results"]
        assert not data["meta"]["partial"] and data["meta"]["total"] == len(rows) > 0
        assert all(r["title"] and r["button"] and r["url"] for r in rows)
        print("[PASS]", len(rows), "shows,", len(data["meta"]["categories"]), "categories")
