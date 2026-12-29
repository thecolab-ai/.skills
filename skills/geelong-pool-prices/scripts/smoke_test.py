#!/usr/bin/env python3
"""Check the table parser and one live price page."""
from datetime import date
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
PAGE = ('<html><title>{title}</title><table>{rows}</table><p>{expiry}</p>'
        '<div class="alert alert-warning">{notice}</div><p>{updated}</p></html>').format(
            rows="".join(SAMPLE["table"]), **SAMPLE)


def check_fixture():
    rows, meta = cli.parse(PAGE, "Leisurelink", date(2027, 6, 30))
    assert meta["valid_until"] == "2027-06-30" and meta["latest_data"] == "2026-07-01"
    assert rows[0]["price"] == "Free" and rows[2]["price"] == "$6.02"
    assert rows[3]["price"] == "$8.04" and "seasonal" in rows[3]["section"]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: section labels, prices and expiry")
    data = cli.lookup(["leisurelink"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert data["meta"]["total"] == len(data["results"]) > 0
    print("[PASS] live Leisurelink prices", len(data["results"]), data["meta"]["valid_until"])
