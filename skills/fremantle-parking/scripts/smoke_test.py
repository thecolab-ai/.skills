#!/usr/bin/env python3
"""Verify Fremantle machine and app rates and live coverage."""
import json
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PARTS = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = "".join(PARTS)


def fixtures():
    rows, m = cli.parse(PAGE, cli.datetime(2026, 12, 23, tzinfo=cli.PERTH))
    assert m["total"] == 4 and m["source_rows"] == 7 and not m["partial"]
    assert rows[2]["rates"][1]["ticket_machine"] == "$2.90 per hr (Sat & Sun)"
    assert rows[3]["rates"][0]["easypark"] == "$13.00 p/day (Mon-Fri)"
    print("[PASS] fixture groups and day conditions")


def main():
    fixtures()
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network", data["error"])
            return 0
        print("[FAIL]", data["error"])
        return 1
    m = data["meta"]
    assert m["linked_schedule"] and 0 < m["returned"] <= m["total"] and m["currency"] == "AUD"
    print("[PASS] live", m["latest_data"], m["returned"], "of", m["total"], m["skipped"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
