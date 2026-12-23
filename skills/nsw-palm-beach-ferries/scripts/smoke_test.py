#!/usr/bin/env python3
"""Check fare table shapes offline and live."""
from datetime import datetime
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T09:00:00+00:00")


def fixture():
    body = SAMPLE["header"]
    for service, route in cli.ROUTES.items():
        body += f'<table><tr><td colspan="2">{service}</td></tr><tr><td colspan="2">{route}</td></tr>'
        body += '<tr><td></td><td>Single Ticket</td></tr>'
        names = ["Adult", "Child", "Concession"]
        if service.startswith("Ettalong"):
            names.append("Hop*")
        for i, name in enumerate(names):
            body += SAMPLE["ticket"].format(label=name, price=f"${i+1}.20")
        body += "</table>"
    body += SAMPLE["notes"] + SAMPLE["freight"]
    for name in ("Bicycles & similar", "Small", "Medium", "Large"):
        body += SAMPLE["card"].format(price="$8.90", name=name)
    return body + "</section></html>"


PAGE = fixture()


def check_fixture():
    rows, meta = cli.parse(PAGE, 2026)
    assert len(rows) == 7 and rows[3]["single_fare"] == "$4.20"
    assert rows[3]["route"] == "Wagstaffe – Ettalong Beach"
    assert meta["freight"][1]["category"] == "Small" and meta["freight"][1]["price"] == "$8.90"
    print("[PASS] fixture fares and freight")


def main():
    check_fixture()
    result = cli.lookup([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    meta = result["meta"]
    assert len(result["results"]) + len(meta["skipped_fares"]) == meta["ticket_total"] == 7
    assert meta["freight_count"] + len(meta["skipped_freight"]) == 4 and meta["conditions"]
    assert any(r["ticket"] == "Hop*" for r in result["results"]) or any(
        name.endswith(" / Hop*") for name in meta["skipped_fares"])
    print("[PASS] live", meta["matched"], "verified tickets and", meta["freight_count"], "freight categories", meta["warnings"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
