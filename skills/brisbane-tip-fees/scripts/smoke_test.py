#!/usr/bin/env python3
"""Check an eight-row Council table and a live fee page."""
from datetime import datetime
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-12-23T12:00:00+00:00")
PAGE = (f'<html><link rel="canonical" href="{cli.URL}"><h2>Fees and charges</h2>'
        f'<h3>Waste vouchers</h3><p>{SAMPLE["vouchers"]}</p><h3>Domestic waste</h3>'
        f'{cli.TITLE}{cli.LIGHT}</span><div data-cmp-data-layer="{{&quot;repo:modifyDate&quot;:'
        f'&quot;{SAMPLE["stamp"]}&quot;}}">{SAMPLE["table"]}</div><p>{SAMPLE["condition"]}</p>'
        '<h3>Commercial waste</h3><h4>Demolition and Asbestos Industry Association</h4></html>')


def fixture():
    groups, issues, notes = cli.parse(PAGE, "domestic", NOW)
    assert len(issues) == 2 and "1,000 kilograms" in notes
    group, = groups
    assert group["vehicle"] == cli.LIGHT and group["table_modified"] == SAMPLE["stamp"]
    rows = group["rates"]
    assert len(rows) == 8
    assert rows[1] == dict(waste_type=cli.GENERAL, load_weight="100kg to 500kg", fee="$85.40")
    assert rows[4]["waste_type"] == cli.GREEN and rows[4]["fee"] == "$26.60"
    assert rows[6]["fee"] == "$1,618.30 per load plus $345.40 per tonne"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture vehicle weight bands and compound fee")
    data = cli.lookup(["--stream", "domestic"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert data["results"], data.get("error")
        m = data["meta"]
        assert m["returned"] + m["skipped_count"] == m["total_expected"]
        print("[PASS] live", m["returned"], "domestic fees", m["latest_data"], m["issues"])
