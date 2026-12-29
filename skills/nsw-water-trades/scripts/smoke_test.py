#!/usr/bin/env python3
"""Check zone, market and price units offline and against a live month."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def check_fixture():
    system, = SAMPLE["month"]["water_sources"]
    rows = cli.parse(system, 11904, "2026-11")
    assert len(rows) == 5 and rows[0]["commercial_quantity"] == 9781.6
    assert rows[0]["vwap_aud"] == "300.7576" and rows[0]["price_unit"] == "AUD/ML"
    assert rows[2]["vwap_aud"] == "9428.9272" and rows[2]["quantity_unit"] == "shares"


if __name__ == "__main__":
    check_fixture()
    live = cli.request(["Lachlan", "--month", "2026-11"])
    if "error" in live and live["error"]["code"] in (4, 5):
        print("[SKIP]", live["error"]["message"])
    else:
        assert "error" not in live, live.get("error")
        m = live["meta"]
        assert m["returned"] == m["total"] > 0 and m["paging_complete"]
        assert all(r["month"] == "2026-11" for r in live["results"])
        print("[PASS] fixture and live", m["water_source"], m["latest_data"], m["total"], "market rows")
