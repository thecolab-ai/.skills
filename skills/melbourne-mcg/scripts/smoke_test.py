#!/usr/bin/env python3
"""Check MCG schedule and gate rows."""
from datetime import date
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
PAGE = "".join(SAMPLE["cards"]) + "</html>"
DAY = date(2026, 12, 23)


def check_fixture():
    rows, count = cli.listing(PAGE, DAY)
    assert count == len(rows) == 2 and rows[1]["date"] == "2027-01-01"
    gates = cli.gates(SAMPLE["detail"], rows[0])
    assert gates[1]["timing"] == "9:00–11:00am" and gates[2]["description"] == "Gate 2"
    shield, _ = cli.listing(SAMPLE["shield_card"], DAY)
    assert cli.gates(SAMPLE["shield_detail"], shield[0]) == [
        {"label": "Public & Members' Reserve", "description": "Gate 2", "timing": "2:00pm"}
    ]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture calendar")
    result = cli.lookup([])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] network error", result["error"]["message"])
    else:
        assert result["results"], result.get("error")
        assert result["meta"]["dated_cards"] >= len(result["results"])
        print("[PASS] live MCG page", len(result["results"]))
