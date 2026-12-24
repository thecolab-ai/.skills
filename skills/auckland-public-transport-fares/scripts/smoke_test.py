#!/usr/bin/env python3
"""Check embedded tables and both AT fare sources."""
import html
import json
from pathlib import Path

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def card(title, axis, labels):
    columns = [{"label": axis.replace("_", " ").capitalize(), "alias": axis}, {"label": "Fare", "alias": "fare"}]
    rows = [{axis: v, "fare": f"${i + 1}.20"} for i, v in enumerate(labels)]
    template = (FIXTURES / "table.html").read_text()
    bus = axis == "distance"
    return template.format(card=title if bus else "", table="" if bus else title,
                           headers=html.escape(json.dumps(columns)), rows=html.escape(json.dumps(rows)))


def section(name, cards, notes, subtitle=""):
    return (FIXTURES / "fare.html").read_text().format(name=name, cards=cards, notes=notes, subtitle=subtitle)


def fixture():
    parts = []
    for group in sorted(cli.BUS_GROUPS):
        hop = "AT HOP fares"
        if group.startswith("Adult "):
            hop = "AT HOP and contactless fares"
        if group.startswith("Secondary "):
            hop = "AT HOP concession"
        cards = card(hop, "distance", cli.DISTANCES) + card("Cash fares", "distance", cli.DISTANCES)
        parts.append(section(group, cards, "Test conditions"))
    for name in sorted(cli.BUS_RULES | cli.PAYMENT):
        parts.append(section(name, "", "Example rule"))
    return '<html>Last updated <time datetime="2020-06-02">02/06/2020</time>' + "".join(parts) + "</html>"


if __name__ == "__main__":
    assert len(cli.parse(fixture(), False)[1]) == 8
    print("[PASS] fixture")
    for mode in cli.URLS:
        result = cli.lookup([mode])
        if "error" in result:
            error = result["error"]
            if error["code"] in (4, 5):
                print("[SKIP]", error["message"])
                break
            print("[FAIL]", error["message"])
            raise SystemExit(1)
        assert result["meta"]["paging_complete"] and result["meta"]["total"] == len(result["results"])
        print("[PASS]", mode, len(result["results"]), result["meta"]["latest_data"])
